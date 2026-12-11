#include "wifi.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "esp_event.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "sdkconfig.h"

#include "wifi_policy.h"

static const char *TAG = "wifi";

#define AP_DELAY_US        ((int64_t)CONFIG_AA_AP_DELAY_S * 1000000)
#define CONNECT_TIMEOUT_US (30 * 1000000LL)   /* associated but no IP: give up the attempt */
#define TICK_MS            500
#define SCAN_WAIT_MS       8000
#define SCAN_MAX_RECORDS   30

static SemaphoreHandle_t s_lock;
static wifi_event_cb_t s_cb;
static wifi_ap_cb_t s_ap_cb;
static esp_netif_t *s_sta, *s_ap;
static char s_ap_ssid[33];     /* set once in wifi_init */

/* Guarded by s_lock */
static char s_ssid[33], s_pass[65];
static bool s_net_pending;     /* wifi_set_network() called; the supervisor applies it */
static bool s_connected, s_connecting, s_scanning, s_ap_on;
static bool s_fast_retry;      /* network just changed: retry soon even with the AP on */
static bool s_drop_sent;       /* stuck attempt: esp_wifi_disconnect() already called */
static int64_t s_down_since;   /* lost connection (or boot) */
static int64_t s_up_since;     /* last GOT_IP */
static int64_t s_connect_at;   /* last esp_wifi_connect() */
static int64_t s_retry_at = -1;
static int s_reason, s_ap_clients;
static char s_ip[16];

static void lock(void)   { xSemaphoreTake(s_lock, portMAX_DELAY); }
static void unlock(void) { xSemaphoreGive(s_lock); }

static void on_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    (void)arg;
    int64_t now = esp_timer_get_time();
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        lock();
        s_retry_at = now;
        unlock();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        const wifi_event_sta_disconnected_t *e = data;
        lock();
        bool was = s_connected;
        if (was) s_down_since = now;
        s_connected = false;
        s_connecting = false;
        s_ip[0] = '\0';
        s_reason = e->reason;
        int64_t delay = wifi_policy_retry_delay_us(s_ap_on, s_fast_retry);
        s_retry_at = now + delay;
        s_fast_retry = false;
        unlock();
        ESP_LOGW(TAG, "disconnected (reason %d), retry in %lld ms", e->reason, delay / 1000);
        if (was && s_cb) s_cb(false);
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        const ip_event_got_ip_t *e = data;
        lock();
        s_connected = true;
        s_connecting = false;
        s_fast_retry = false;
        s_reason = 0;
        s_up_since = now;
        snprintf(s_ip, sizeof(s_ip), IPSTR, IP2STR(&e->ip_info.ip));
        unlock();
        ESP_LOGI(TAG, "got ip " IPSTR, IP2STR(&e->ip_info.ip));
        if (s_cb) s_cb(true);
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_AP_STACONNECTED) {
        lock();
        s_ap_clients++;
        unlock();
        ESP_LOGI(TAG, "AP: client connected");
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_AP_STADISCONNECTED) {
        lock();
        if (s_ap_clients > 0) s_ap_clients--;
        unlock();
        ESP_LOGI(TAG, "AP: client left");
    }
}

static void make_sta_config(wifi_config_t *wc, const char *ssid, const char *pass)
{
    memset(wc, 0, sizeof(*wc));
    strlcpy((char *)wc->sta.ssid, ssid, sizeof(wc->sta.ssid));
    strlcpy((char *)wc->sta.password, pass, sizeof(wc->sta.password));
    wc->sta.threshold.authmode = pass[0] ? WIFI_AUTH_WPA_PSK : WIFI_AUTH_OPEN;
}

static void start_ap(void)
{
    wifi_config_t wc = { 0 };
    strlcpy((char *)wc.ap.ssid, s_ap_ssid, sizeof(wc.ap.ssid));
    wc.ap.ssid_len = strlen(s_ap_ssid);
    wc.ap.channel = 1;
    wc.ap.max_connection = 2;
    wc.ap.pmf_cfg.required = false;
    if (strlen(CONFIG_AA_AP_PASS) >= 8) {
        strlcpy((char *)wc.ap.password, CONFIG_AA_AP_PASS, sizeof(wc.ap.password));
        wc.ap.authmode = WIFI_AUTH_WPA2_PSK;
    } else {
        ESP_LOGW(TAG, "AP password shorter than 8 chars, AP is open");
        wc.ap.authmode = WIFI_AUTH_OPEN;
    }
    if (esp_wifi_set_mode(WIFI_MODE_APSTA) != ESP_OK || esp_wifi_set_config(WIFI_IF_AP, &wc) != ESP_OK) {
        ESP_LOGE(TAG, "could not start the access point");
        return;
    }
    lock();
    s_ap_on = true;
    s_ap_clients = 0;
    unlock();
    ESP_LOGW(TAG, "access point '%s' on, open " WIFI_AP_URL, s_ap_ssid);
    if (s_ap_cb) s_ap_cb(true);
}

static void stop_ap(void)
{
    if (esp_wifi_set_mode(WIFI_MODE_STA) != ESP_OK) {
        ESP_LOGE(TAG, "could not stop the access point");
        return;
    }
    lock();
    s_ap_on = false;
    s_ap_clients = 0;
    unlock();
    ESP_LOGI(TAG, "Wi-Fi is back: access point closed");
    if (s_ap_cb) s_ap_cb(false);
}

/* Runs in the supervisor so that all connect/config calls come from one task. */
static void apply_pending_network(void)
{
    wifi_config_t wc;
    lock();
    bool apply = s_net_pending && !s_scanning;
    if (apply) {
        s_net_pending = false;
        make_sta_config(&wc, s_ssid, s_pass);
    }
    unlock();
    if (!apply) return;

    ESP_LOGI(TAG, "switching to '%s'", (const char *)wc.sta.ssid);
    /* Stop the current attempt first: set_config is refused while connecting */
    esp_wifi_disconnect();
    esp_err_t err = esp_wifi_set_config(WIFI_IF_STA, &wc);
    if (err != ESP_OK) ESP_LOGE(TAG, "set_config failed: %s, retrying", esp_err_to_name(err));
    int64_t now = esp_timer_get_time();
    lock();
    /* Try again on the next tick (with the latest s_ssid/s_pass) */
    if (err != ESP_OK) s_net_pending = true;
    /* The disconnect event may already have reported the loss: report it once */
    bool was = s_connected;
    if (was) s_down_since = now;
    s_connected = false;
    s_connecting = false;
    s_ip[0] = '\0';
    s_reason = 0;
    /* The disconnect event (if any) comes later and keeps the short delay */
    s_retry_at = now + WIFI_FAST_RETRY_US;
    s_fast_retry = true;
    unlock();
    if (was && s_cb) s_cb(false);
}

/* Decides when to reconnect and when to open or close the access point. */
static void supervisor_task(void *arg)
{
    (void)arg;
    for (;;) {
        vTaskDelay(pdMS_TO_TICKS(TICK_MS));
        apply_pending_network();

        int64_t now = esp_timer_get_time();
        lock();
        const wifi_policy_in_t in = {
            .now_us = now,
            .have_ssid = s_ssid[0] != '\0',
            .connected = s_connected,
            .connecting = s_connecting,
            .scanning = s_scanning,
            .ap_on = s_ap_on,
            .down_since_us = s_down_since,
            .up_since_us = s_up_since,
            .ap_clients = s_ap_clients,
            .retry_at_us = s_retry_at,
        };
        wifi_policy_out_t out = wifi_policy_step(&in, AP_DELAY_US);
        if (out.connect) {
            s_connecting = true;
            s_connect_at = now;
            s_retry_at = -1;
            s_drop_sent = false;
        }
        bool stuck = s_connecting && !out.connect && now - s_connect_at >= CONNECT_TIMEOUT_US;
        bool give_up = false;
        if (stuck && s_drop_sent) {
            /* No disconnect event after the drop: schedule the next try ourselves */
            stuck = false;
            give_up = true;
            s_connecting = false;
            s_drop_sent = false;
            s_retry_at = now + wifi_policy_retry_delay_us(s_ap_on, false);
        } else if (stuck) {
            s_drop_sent = true;
            s_connect_at = now;
        }
        unlock();

        /* A running scan owns the radio: change the mode on a later tick */
        if (!in.scanning) {
            if (out.start_ap) {
                start_ap();
            } else if (out.stop_ap) {
                stop_ap();
            }
        }
        if (out.connect) {
            ESP_LOGD(TAG, "connecting");
            if (esp_wifi_connect() != ESP_OK) {
                lock();
                s_connecting = false;
                s_retry_at = now + wifi_policy_retry_delay_us(s_ap_on, false);
                unlock();
            }
        }
        if (stuck) {
            /* The disconnect event schedules the next try */
            ESP_LOGW(TAG, "no IP after %lld s, dropping the attempt", CONNECT_TIMEOUT_US / 1000000);
            esp_wifi_disconnect();
        }
        if (give_up) ESP_LOGW(TAG, "no disconnect event after the drop, retrying anyway");
    }
}

esp_err_t wifi_init(wifi_event_cb_t cb, wifi_ap_cb_t ap_cb)
{
    s_cb = cb;
    s_ap_cb = ap_cb;
    s_lock = xSemaphoreCreateMutex();
    if (!s_lock) return ESP_ERR_NO_MEM;

    char id[7];
    wifi_get_device_id(id);
    snprintf(s_ap_ssid, sizeof(s_ap_ssid), "air-alert-%s", id);

    ESP_ERROR_CHECK(esp_netif_init());
    esp_err_t err = esp_event_loop_create_default();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) return err;
    s_sta = esp_netif_create_default_wifi_sta();
    s_ap = esp_netif_create_default_wifi_ap();

    /* DHCP option 114 tells newer phones where the sign-in page is */
    static const char portal[] = WIFI_AP_URL;
    esp_netif_dhcps_stop(s_ap);
    esp_netif_dhcps_option(s_ap, ESP_NETIF_OP_SET, ESP_NETIF_CAPTIVEPORTAL_URI,
                           (void *)portal, strlen(portal));
    esp_netif_dhcps_start(s_ap);

    const wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));
    /* Credentials live in our own NVS namespace */
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_event, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_event, NULL));
    return ESP_OK;
}

esp_err_t wifi_start(const char *ssid, const char *pass)
{
    wifi_config_t wc;
    lock();
    strlcpy(s_ssid, ssid, sizeof(s_ssid));
    strlcpy(s_pass, pass, sizeof(s_pass));
    make_sta_config(&wc, s_ssid, s_pass);
    s_down_since = esp_timer_get_time();
    s_retry_at = -1;   /* STA_START schedules the first try */
    unlock();

    esp_err_t err = esp_wifi_set_mode(WIFI_MODE_STA);
    if (err == ESP_OK) err = esp_wifi_set_config(WIFI_IF_STA, &wc);
    if (err == ESP_OK) err = esp_wifi_start();
    if (err != ESP_OK) return err;
    /* At the default 20 dBm SuperMini boards on laptop USB power are not heard at all: on
     * 11.12.2026 the debug board's access point was invisible to a laptop and a phone at
     * 20 dBm and showed up at once at 8.5 dBm (same fix as in jk-bms-web). */
    esp_wifi_set_max_tx_power(CONFIG_AA_WIFI_TX_POWER_QDBM);
    if (ssid[0]) {
        ESP_LOGI(TAG, "STA, ssid='%s'", ssid);
    } else {
        ESP_LOGW(TAG, "no network saved: opening access point '%s'", s_ap_ssid);
    }
    if (xTaskCreate(supervisor_task, "wifi_sup", 4096, NULL, 5, NULL) != pdPASS) return ESP_ERR_NO_MEM;
    return ESP_OK;
}

void wifi_set_network(const char *ssid, const char *pass)
{
    lock();
    strlcpy(s_ssid, ssid, sizeof(s_ssid));
    strlcpy(s_pass, pass, sizeof(s_pass));
    s_net_pending = true;
    unlock();
}

void wifi_get_status(wifi_status_t *out)
{
    memset(out, 0, sizeof(*out));
    lock();
    strlcpy(out->ssid, s_ssid, sizeof(out->ssid));
    out->connected = s_connected;
    strlcpy(out->ip, s_ip, sizeof(out->ip));
    out->reason = s_reason;
    out->ap = s_ap_on;
    out->ap_clients = s_ap_clients;
    unlock();
    strlcpy(out->ap_ssid, s_ap_ssid, sizeof(out->ap_ssid));
    wifi_ap_record_t rec;
    if (out->connected && esp_wifi_sta_get_ap_info(&rec) == ESP_OK) out->rssi = rec.rssi;
}

static int by_rssi(const void *a, const void *b)
{
    return ((const wifi_net_t *)b)->rssi - ((const wifi_net_t *)a)->rssi;
}

int wifi_scan(wifi_net_t *out, int max)
{
    if (max <= 0) return 0;
    /* A scan cannot run during a connection attempt: wait for it to finish */
    for (int waited = 0;; waited += 100) {
        lock();
        bool busy = s_connecting || s_scanning || s_net_pending;
        if (!busy) s_scanning = true;
        unlock();
        if (!busy) break;
        if (waited >= SCAN_WAIT_MS) return -1;
        vTaskDelay(pdMS_TO_TICKS(100));
    }

    int n = -1;
    uint16_t count = 0;
    wifi_ap_record_t *recs = NULL;
    if (esp_wifi_scan_start(NULL, true) == ESP_OK && esp_wifi_scan_get_ap_num(&count) == ESP_OK) {
        if (count > SCAN_MAX_RECORDS) count = SCAN_MAX_RECORDS;
        recs = calloc(count ? count : 1, sizeof(*recs));
        if (recs && esp_wifi_scan_get_ap_records(&count, recs) == ESP_OK) {
            n = 0;
            for (int i = 0; i < count; i++) {
                const char *name = (const char *)recs[i].ssid;
                if (name[0] == '\0') continue;   /* hidden network */
                int j = 0;
                while (j < n && strcmp(out[j].ssid, name) != 0) j++;
                if (j < n) {
                    if (recs[i].rssi > out[j].rssi) out[j].rssi = recs[i].rssi;
                    continue;
                }
                if (n >= max) continue;
                strlcpy(out[n].ssid, name, sizeof(out[n].ssid));
                out[n].rssi = recs[i].rssi;
                out[n].secure = recs[i].authmode != WIFI_AUTH_OPEN;
                n++;
            }
            qsort(out, n, sizeof(*out), by_rssi);
        }
    }
    /* get_ap_records frees the driver's list; on failure free it here */
    if (n < 0) esp_wifi_clear_ap_list();
    free(recs);

    lock();
    s_scanning = false;
    unlock();
    return n;
}

bool wifi_is_connected(void)
{
    if (!s_lock) return false;
    lock();
    bool c = s_connected;
    unlock();
    return c;
}

void wifi_get_device_id(char out[7])
{
    uint8_t mac[6] = { 0 };
    esp_read_mac(mac, ESP_MAC_WIFI_STA);
    snprintf(out, 7, "%02x%02x%02x", mac[3], mac[4], mac[5]);
}
