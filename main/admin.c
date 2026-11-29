#include "admin.h"

#include <stdlib.h>
#include <string.h>
#include "cJSON.h"
#include "esp_netif.h"
#include "dns_server.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "esp_system.h"
#include "esp_timer.h"

#include "admin_form.h"
#include "admin_page.h"
#include "alert_log.h"
#include "alert_state.h"
#include "clock.h"
#include "mqtt.h"
#include "notify.h"
#include "ota.h"
#include "volume.h"
#include "wifi.h"

static const char *TAG = "admin";

#define BODY_MAX 2048
#define SCAN_MAX 20

static settings_t *s_settings;
static bool s_setup_mode;
/* Written by admin_set_captive() (Wi-Fi supervisor task), read by httpd handlers. */
static volatile bool s_captive;
static dns_server_handle_t s_dns;
static esp_timer_handle_t s_restart_timer;

static void do_restart(void *arg)
{
    (void)arg;
    esp_restart();
}

static void restart_soon(void)
{
    if (!s_restart_timer) {
        const esp_timer_create_args_t a = { .callback = do_restart, .name = "restart" };
        esp_timer_create(&a, &s_restart_timer);
    }
    esp_timer_start_once(s_restart_timer, 1000 * 1000);
}

/* Returns true if the request may proceed; otherwise a 401 has been sent. */
static bool authorized(httpd_req_t *req)
{
    if (s_setup_mode) return true;

    char hdr[200] = "";
    size_t n = httpd_req_get_hdr_value_len(req, "Authorization");
    if (n > 0 && n < sizeof(hdr)) httpd_req_get_hdr_value_str(req, "Authorization", hdr, sizeof(hdr));
    if (admin_basic_auth_ok(hdr, "admin", s_settings->admin_pass)) return true;

    httpd_resp_set_status(req, "401 Unauthorized");
    httpd_resp_set_hdr(req, "WWW-Authenticate", "Basic realm=\"air-alert\", charset=\"UTF-8\"");
    httpd_resp_sendstr(req, "Unauthorized");
    return false;
}

static esp_err_t send_json(httpd_req_t *req, cJSON *obj)
{
    char *txt = cJSON_PrintUnformatted(obj);
    cJSON_Delete(obj);
    if (!txt) return httpd_resp_send_500(req);
    httpd_resp_set_type(req, "application/json");
    esp_err_t err = httpd_resp_sendstr(req, txt);
    free(txt);
    return err;
}

static esp_err_t h_root(httpd_req_t *req)
{
    if (!authorized(req)) return ESP_OK;
    httpd_resp_set_type(req, "text/html; charset=utf-8");
    return httpd_resp_send(req, ADMIN_HTML, sizeof(ADMIN_HTML) - 1);
}

/* Non-secret settings to prefill the form. */
static esp_err_t h_config(httpd_req_t *req)
{
    if (!authorized(req)) return ESP_OK;
    cJSON *o = cJSON_CreateObject();
    cJSON_AddStringToObject(o, "ssid", s_settings->wifi_ssid);
    cJSON_AddStringToObject(o, "muri", s_settings->mqtt_uri);
    cJSON_AddStringToObject(o, "muser", s_settings->mqtt_user);
    cJSON_AddStringToObject(o, "mtopic", s_settings->mqtt_topic);
    return send_json(req, o);
}

static esp_err_t h_status(httpd_req_t *req)
{
    if (!authorized(req)) return ESP_OK;
    char id[7];
    wifi_get_device_id(id);
    cJSON *o = cJSON_CreateObject();
    cJSON_AddStringToObject(o, "state", alert_state_name(alert_state_get()));
    cJSON_AddBoolToObject(o, "wifi", wifi_is_connected());
    cJSON_AddBoolToObject(o, "mqtt", mqtt_is_connected());
    cJSON_AddBoolToObject(o, "time_synced", clock_is_synced());
    cJSON_AddStringToObject(o, "id", id);
    cJSON_AddNumberToObject(o, "volume", volume_now());
    cJSON_AddNumberToObject(o, "uptime_s", (double)(esp_timer_get_time() / 1000000));
    ota_status_json(o);
    return send_json(req, o);
}

/* Read the whole request body (shorter than max) into a malloc'd C string.
 * Returns NULL if the body is missing, too long or broken; the reply (or
 * ESP_FAIL to drop the socket) is then in *ret. */
static char *recv_body(httpd_req_t *req, size_t max, esp_err_t *ret)
{
    if (req->content_len == 0 || req->content_len >= max) {
        *ret = httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "bad body");
        return NULL;
    }
    char *body = malloc(max);
    if (!body) {
        *ret = httpd_resp_send_500(req);
        return NULL;
    }
    size_t got = 0;
    while (got < req->content_len) {
        int r = httpd_req_recv(req, body + got, req->content_len - got);
        if (r <= 0) {
            free(body);
            *ret = ESP_FAIL;
            return NULL;
        }
        got += r;
    }
    body[got] = '\0';
    return body;
}

static esp_err_t send_text(httpd_req_t *req, const char *status, const char *txt)
{
    if (status) httpd_resp_set_status(req, status);
    httpd_resp_set_type(req, "text/plain; charset=utf-8");
    return httpd_resp_sendstr(req, txt);
}

/* Copy a form field into dst. Returns false (and names the field in *bad)
 * if the decoded value does not fit. */
static bool take(const char *body, const char *key, char *dst, size_t len, bool keep_if_empty,
                 const char **bad)
{
    char tmp[129];
    int r = admin_form_field(body, key, tmp, len < sizeof(tmp) ? len : sizeof(tmp));
    if (r < 0) {
        *bad = key;
        return false;
    }
    if (r == 0 || (keep_if_empty && tmp[0] == '\0')) return true;
    strlcpy(dst, tmp, len);
    return true;
}

static esp_err_t h_save(httpd_req_t *req)
{
    if (!authorized(req)) return ESP_OK;
    esp_err_t ret;
    char *body = recv_body(req, BODY_MAX, &ret);
    if (!body) return ret;

    settings_t n = *s_settings;
    const char *bad = NULL;
    bool ok = take(body, "muri",   n.mqtt_uri,   sizeof(n.mqtt_uri),   false, &bad)
           && take(body, "muser",  n.mqtt_user,  sizeof(n.mqtt_user),  false, &bad)
           && take(body, "mpass",  n.mqtt_pass,  sizeof(n.mqtt_pass),  true,  &bad)
           && take(body, "mtopic", n.mqtt_topic, sizeof(n.mqtt_topic), false, &bad)
           && take(body, "apass",  n.admin_pass, sizeof(n.admin_pass), true,  &bad);
    free(body);
    if (!ok) {
        char msg[64];
        snprintf(msg, sizeof(msg), "Field '%s' is too long, nothing saved", bad);
        return httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, msg);
    }

    if (settings_save(&n) != ESP_OK) return httpd_resp_send_500(req);
    *s_settings = n;

    httpd_resp_set_type(req, "text/html; charset=utf-8");
    httpd_resp_sendstr(req, "<!doctype html><meta charset=\"utf-8\"><meta name=\"viewport\" "
                            "content=\"width=device-width\"><p>Збережено, перезавантаження…</p>");
    restart_soon();
    return ESP_OK;
}

static esp_err_t h_wifi_get(httpd_req_t *req)
{
    if (!authorized(req)) return ESP_OK;
    wifi_status_t w;
    wifi_get_status(&w);
    cJSON *o = cJSON_CreateObject();
    cJSON_AddStringToObject(o, "ssid", w.ssid);
    cJSON_AddBoolToObject(o, "connected", w.connected);
    cJSON_AddStringToObject(o, "ip", w.ip);
    cJSON_AddNumberToObject(o, "rssi", w.rssi);
    cJSON_AddNumberToObject(o, "reason", w.reason);
    cJSON_AddBoolToObject(o, "ap", w.ap);
    cJSON_AddNumberToObject(o, "ap_clients", w.ap_clients);
    cJSON_AddStringToObject(o, "ap_ssid", w.ap_ssid);
    return send_json(req, o);
}

static esp_err_t h_wifi_scan(httpd_req_t *req)
{
    if (!authorized(req)) return ESP_OK;
    wifi_net_t *nets = calloc(SCAN_MAX, sizeof(*nets));
    if (!nets) return httpd_resp_send_500(req);
    int n = wifi_scan(nets, SCAN_MAX);
    if (n < 0) {
        free(nets);
        return send_text(req, "503 Service Unavailable", "Зайнято, спробуйте ще раз");
    }
    cJSON *a = cJSON_CreateArray();
    for (int i = 0; i < n; i++) {
        cJSON *o = cJSON_CreateObject();
        cJSON_AddStringToObject(o, "ssid", nets[i].ssid);
        cJSON_AddNumberToObject(o, "rssi", nets[i].rssi);
        cJSON_AddBoolToObject(o, "secure", nets[i].secure);
        cJSON_AddItemToArray(a, o);
    }
    free(nets);
    ESP_LOGD(TAG, "scan: %d networks", n);
    return send_json(req, a);
}

static esp_err_t h_wifi_set(httpd_req_t *req)
{
    if (!authorized(req)) return ESP_OK;
    /* CSRF guard: a custom header makes browsers send a CORS preflight, which
     * this server does not answer, so other sites cannot post this form (also
     * in first-setup mode, where there is no password). */
    char xrw[16] = "";
    if (httpd_req_get_hdr_value_str(req, "X-Requested-With", xrw, sizeof(xrw)) != ESP_OK ||
        strcmp(xrw, "air-alert") != 0) {
        return send_text(req, "403 Forbidden", "Потрібен заголовок X-Requested-With");
    }
    esp_err_t ret;
    char *body = recv_body(req, BODY_MAX, &ret);
    if (!body) return ret;

    settings_t n = *s_settings;
    const char *err = NULL;
    bool ok = admin_wifi_form(body, s_settings->wifi_ssid, s_settings->wifi_pass,
                              n.wifi_ssid, n.wifi_pass, &err);
    free(body);
    if (!ok) return send_text(req, "400 Bad Request", err);

    if (settings_save(&n) != ESP_OK) return httpd_resp_send_500(req);
    *s_settings = n;
    ESP_LOGI(TAG, "Wi-Fi network set to '%s'", n.wifi_ssid);

    if (s_setup_mode) {
        /* Restart so the board comes up in normal mode with the admin password */
        send_text(req, NULL, "Збережено, перезавантаження…");
        restart_soon();
        return ESP_OK;
    }
    wifi_set_network(n.wifi_ssid, n.wifi_pass);
    char msg[80];
    snprintf(msg, sizeof(msg), "Підключаюсь до «%s»…", n.wifi_ssid);
    return send_text(req, NULL, msg);
}

static esp_err_t h_ota(httpd_req_t *req)
{
    if (!authorized(req)) return ESP_OK;
    return ota_upload_handler(req);
}

static esp_err_t h_test(httpd_req_t *req)
{
    if (!authorized(req)) return ESP_OK;
    char q[32], v[8];
    int track = 0;
    if (httpd_req_get_url_query_str(req, q, sizeof(q)) == ESP_OK
        && httpd_query_key_value(q, "track", v, sizeof(v)) == ESP_OK) {
        track = atoi(v);
    }
    if (track < 1 || track > 4) return httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "track 1..4");
    notify_play(track);
    return httpd_resp_sendstr(req, "ok");
}

static esp_err_t h_volume_get(httpd_req_t *req)
{
    if (!authorized(req)) return ESP_OK;
    volume_sched_t s;
    volume_get(&s);
    char *txt = volume_sched_to_json(&s);
    if (!txt) return httpd_resp_send_500(req);
    httpd_resp_set_type(req, "application/json");
    esp_err_t err = httpd_resp_sendstr(req, txt);
    free(txt);
    return err;
}

static esp_err_t h_volume_set(httpd_req_t *req)
{
    if (!authorized(req)) return ESP_OK;
    esp_err_t ret;
    char *body = recv_body(req, VOLUME_JSON_MAX, &ret);
    if (!body) return ret;

    volume_sched_t s;
    char err[128];
    bool ok = volume_sched_from_json(body, &s, err, sizeof(err));
    free(body);
    if (!ok) return send_text(req, "400 Bad Request", err);
    if (volume_set(&s) != ESP_OK) return httpd_resp_send_500(req);
    return httpd_resp_sendstr(req, "ok");
}

static esp_err_t h_volume_test(httpd_req_t *req)
{
    if (!authorized(req)) return ESP_OK;
    char q[32], v[8];
    int track = 0, vol = -1;
    if (httpd_req_get_url_query_str(req, q, sizeof(q)) == ESP_OK) {
        char *end;
        if (httpd_query_key_value(q, "track", v, sizeof(v)) == ESP_OK) {
            long n = strtol(v, &end, 10);
            if (end != v && *end == '\0') track = (int)n;
        }
        if (httpd_query_key_value(q, "vol", v, sizeof(v)) == ESP_OK) {
            long n = strtol(v, &end, 10);
            if (end != v && *end == '\0') vol = (int)n;
        }
    }
    if (track < 1 || track > 4 || vol < 0 || vol > VOLUME_MAX) {
        return httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "track 1..4, vol 0..30");
    }
    if (!notify_test_volume(track, vol)) return send_text(req, "409 Conflict", "Зараз грає звук");
    return httpd_resp_sendstr(req, "ok");
}

static esp_err_t h_volume_test_stop(httpd_req_t *req)
{
    if (!authorized(req)) return ESP_OK;
    notify_stop_test();
    return httpd_resp_sendstr(req, "ok");
}

static esp_err_t h_reset(httpd_req_t *req)
{
    if (!authorized(req)) return ESP_OK;
    settings_erase();
    httpd_resp_sendstr(req, "ok");
    restart_soon();
    return ESP_OK;
}

#define LOG_JSON_MAX 8192

static esp_err_t h_log(httpd_req_t *req)
{
    if (!authorized(req)) return ESP_OK;
    char *buf = malloc(LOG_JSON_MAX);
    if (!buf) return httpd_resp_send_500(req);
    int n = alert_log_to_json(buf, LOG_JSON_MAX);
    if (n < 0) {
        free(buf);
        return httpd_resp_send_500(req);
    }
    httpd_resp_set_type(req, "application/json");
    esp_err_t err = httpd_resp_send(req, buf, n);
    free(buf);
    return err;
}

static esp_err_t h_log_clear(httpd_req_t *req)
{
    if (!authorized(req)) return ESP_OK;
    alert_log_clear();
    return httpd_resp_sendstr(req, "ok");
}

static esp_err_t send_redirect(httpd_req_t *req)
{
    httpd_resp_set_status(req, "302 Found");
    httpd_resp_set_hdr(req, "Location", WIFI_AP_URL);
    /* iOS needs a body to detect the captive portal. */
    return httpd_resp_sendstr(req, "Redirect");
}

/* OS connectivity probes: lead to the admin page only while the AP is on. */
static esp_err_t h_probe(httpd_req_t *req)
{
    if (s_captive) return send_redirect(req);
    return httpd_resp_send_404(req);
}

static esp_err_t h_404(httpd_req_t *req, httpd_err_code_t err)
{
    if (s_captive) return send_redirect(req);
    /* Same as the server's default: send the error and close the socket */
    httpd_resp_send_err(req, err, NULL);
    return ESP_FAIL;
}

void admin_set_captive(bool on)
{
    if (on == s_captive) return;
    if (on) {
        static dns_server_config_t dns = DNS_SERVER_CONFIG_SINGLE("*", "WIFI_AP_DEF");
        s_dns = start_dns_server(&dns);
        if (!s_dns) ESP_LOGE(TAG, "captive DNS failed to start");
        s_captive = true;
    } else {
        s_captive = false;
        stop_dns_server(s_dns);
        s_dns = NULL;
    }
    ESP_LOGI(TAG, "captive portal %s", on ? "on" : "off");
}

esp_err_t admin_start(settings_t *s, bool setup_mode)
{
    s_settings = s;
    s_setup_mode = setup_mode;
    ota_set_setup_mode(setup_mode);

    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    cfg.max_uri_handlers = 24;   /* 19 used now (routes + captive probes) */
    /* POST /volume holds several ~514-byte schedule copies plus cJSON/NVS; POST /ota
     * keeps an esp_app_desc_t on the stack and runs esp_ota_end/esp_image_verify. */
    cfg.stack_size = 8192;
    cfg.lru_purge_enable = true;
    httpd_handle_t srv = NULL;
    esp_err_t err = httpd_start(&srv, &cfg);
    if (err != ESP_OK) return err;

    const httpd_uri_t routes[] = {
        { .uri = "/",       .method = HTTP_GET,  .handler = h_root },
        { .uri = "/config", .method = HTTP_GET,  .handler = h_config },
        { .uri = "/status", .method = HTTP_GET,  .handler = h_status },
        { .uri = "/save",   .method = HTTP_POST, .handler = h_save },
        { .uri = "/wifi",   .method = HTTP_GET,  .handler = h_wifi_get },
        { .uri = "/wifi",   .method = HTTP_POST, .handler = h_wifi_set },
        { .uri = "/wifi/scan", .method = HTTP_GET, .handler = h_wifi_scan },
        { .uri = "/ota",    .method = HTTP_POST, .handler = h_ota },
        { .uri = "/test",   .method = HTTP_POST, .handler = h_test },
        { .uri = "/reset",  .method = HTTP_POST, .handler = h_reset },
        { .uri = "/log",    .method = HTTP_GET,  .handler = h_log },
        { .uri = "/log/clear", .method = HTTP_POST, .handler = h_log_clear },
        { .uri = "/volume", .method = HTTP_GET,  .handler = h_volume_get },
        { .uri = "/volume", .method = HTTP_POST, .handler = h_volume_set },
        { .uri = "/volume/test", .method = HTTP_POST, .handler = h_volume_test },
        { .uri = "/volume/test/stop", .method = HTTP_POST, .handler = h_volume_test_stop },
    };
    for (size_t i = 0; i < sizeof(routes) / sizeof(routes[0]); i++) {
        httpd_register_uri_handler(srv, &routes[i]);
    }

    static const char *probes[] = { "/generate_204", "/hotspot-detect.html", "/connecttest.txt" };
    for (size_t i = 0; i < sizeof(probes) / sizeof(probes[0]); i++) {
        const httpd_uri_t u = { .uri = probes[i], .method = HTTP_GET, .handler = h_probe };
        httpd_register_uri_handler(srv, &u);
    }
    httpd_register_err_handler(srv, HTTPD_404_NOT_FOUND, h_404);

    ESP_LOGI(TAG, "started (%s)", setup_mode ? "first setup, no auth" : "basic auth");
    return ESP_OK;
}
