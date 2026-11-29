#include "ota.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "esp_app_desc.h"
#include "esp_log.h"
#include "esp_ota_ops.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "sdkconfig.h"

#include "notify.h"
#include "ota_check.h"

static const char *TAG = "ota";

#define OTA_CHUNK         4096
#define RESTART_DELAY_US  (1500 * 1000)
#define MAX_RECV_TIMEOUTS 5
/* esp_app_desc_t sits right after the image header (24 B) and the first segment header (8 B). */
#define APP_DESC_OFFSET   32

static esp_timer_handle_t s_rollback_timer;
static volatile bool s_confirmed;
static volatile bool s_setup_mode;
static volatile bool s_busy;            /* an upload is being received */
static volatile bool s_restart_pending; /* written and waiting for the restart */

static void restart_cb(void *arg)
{
    (void)arg;
    esp_restart();
}

static void rollback_cb(void *arg)
{
    (void)arg;
    if (s_confirmed) {
        return;
    }
    ESP_LOGE(TAG, "no broker in %d s: rolling back", CONFIG_AA_OTA_CONFIRM_SEC);
    esp_err_t err = esp_ota_mark_app_invalid_rollback_and_reboot();
    /* Only returns on an error, e.g. ESP_ERR_OTA_ROLLBACK_FAILED when
     * esp_ota_check_rollback_is_possible() finds no valid otadata entry for the
     * other slot (no factory partition here). Restart anyway: this image is still
     * PENDING_VERIFY in otadata, and the bootloader (bootloader_utility.c,
     * bootloader_utility_get_selected_boot_partition) turns every PENDING_VERIFY
     * entry into ABORTED before choosing, so it boots the other slot if its
     * otadata entry is valid. This cannot brick the board: if no entry is valid
     * it tries ota_0, and bootloader_utility_load_boot_image() falls back to
     * any slot that holds a loadable image, including this one (it passed
     * esp_image_verify in esp_ota_end and booted). Coming back here with the
     * state ABORTED, ota_init() no longer arms the rollback timer. */
    ESP_LOGE(TAG, "rollback API refused (%s), restarting so the bootloader decides",
             esp_err_to_name(err));
    esp_restart();
}

static bool running_pending_verify(void)
{
    esp_ota_img_states_t st;
    return esp_ota_get_state_partition(esp_ota_get_running_partition(), &st) == ESP_OK &&
           st == ESP_OTA_IMG_PENDING_VERIFY;
}

esp_err_t ota_init(void)
{
    const esp_partition_t *run = esp_ota_get_running_partition();
    const esp_app_desc_t *d = esp_app_get_description();
    ESP_LOGI(TAG, "running %s from %s", d->version, run ? run->label : "?");
    if (!running_pending_verify()) {
        s_confirmed = true;
        return ESP_OK;
    }
    ESP_LOGW(TAG, "first boot after an update: waiting up to %d s for the broker",
             CONFIG_AA_OTA_CONFIRM_SEC);
    const esp_timer_create_args_t args = {.callback = rollback_cb, .name = "ota_rollback"};
    esp_err_t err = esp_timer_create(&args, &s_rollback_timer);
    if (err == ESP_OK) {
        err = esp_timer_start_once(s_rollback_timer, (uint64_t)CONFIG_AA_OTA_CONFIRM_SEC * 1000000ULL);
    }
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "rollback timer: %s", esp_err_to_name(err));
    }
    return err;
}

void ota_confirm(void)
{
    if (s_confirmed) {
        return;
    }
    if (s_rollback_timer) {
        esp_timer_stop(s_rollback_timer);
    }
    if (running_pending_verify()) {
        esp_err_t err = esp_ota_mark_app_valid_cancel_rollback();
        if (err != ESP_OK) {
            ESP_LOGE(TAG, "mark valid: %s", esp_err_to_name(err));
            return;
        }
        ESP_LOGI(TAG, "new firmware confirmed");
    }
    s_confirmed = true;
    if (s_rollback_timer) {
        esp_timer_delete(s_rollback_timer);
        s_rollback_timer = NULL;
    }
}

void ota_set_setup_mode(bool on)
{
    s_setup_mode = on;
}

void ota_status_json(cJSON *obj)
{
    const esp_app_desc_t *d = esp_app_get_description();
    char sha[9];
    snprintf(sha, sizeof(sha), "%02x%02x%02x%02x", d->app_elf_sha256[0], d->app_elf_sha256[1],
             d->app_elf_sha256[2], d->app_elf_sha256[3]);
    cJSON *fw = cJSON_AddObjectToObject(obj, "fw");
    if (!fw) {
        return;
    }
    cJSON_AddStringToObject(fw, "version", d->version);
    cJSON_AddStringToObject(fw, "date", d->date);
    cJSON_AddStringToObject(fw, "time", d->time);
    cJSON_AddStringToObject(fw, "sha", sha);
}

/* Plain-text reply; the page and ota.sh show it to the user as is. */
static esp_err_t reply(httpd_req_t *req, const char *status, const char *msg)
{
    httpd_resp_set_status(req, status);
    httpd_resp_set_type(req, "text/plain; charset=utf-8");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    return httpd_resp_sendstr(req, msg);
}

/* Reads exactly len bytes; false if the client went away. */
static bool recv_full(httpd_req_t *req, char *buf, size_t len)
{
    size_t got = 0;
    int timeouts = 0;
    while (got < len) {
        int n = httpd_req_recv(req, buf + got, len - got);
        if (n == HTTPD_SOCK_ERR_TIMEOUT && ++timeouts <= MAX_RECV_TIMEOUTS) {
            continue;
        }
        if (n <= 0) {
            return false;
        }
        got += (size_t)n;
    }
    return true;
}

/* Receives the image into part. Returns NULL on success, a user message on a
 * refused or broken image, or "" if the connection dropped (nothing to reply). */
static const char *receive(httpd_req_t *req, const esp_partition_t *part, size_t total)
{
    char *buf = malloc(OTA_CHUNK);
    if (!buf) {
        return "Не вистачає пам'яті";
    }
    esp_ota_handle_t ota = 0;
    bool begun = false;
    const char *fail = NULL;
    size_t done = 0;

    while (done < total) {
        size_t n = total - done < OTA_CHUNK ? total - done : OTA_CHUNK;
        if (!recv_full(req, buf, n)) {
            ESP_LOGE(TAG, "connection lost after %u bytes", (unsigned)done);
            fail = "";
            break;
        }
        if (!begun) {
            fail = ota_check_image((const uint8_t *)buf, n, CONFIG_IDF_FIRMWARE_CHIP_ID,
                                   esp_app_get_description()->project_name);
            if (fail) {
                break;
            }
            esp_app_desc_t desc;
            memcpy(&desc, buf + APP_DESC_OFFSET, sizeof(desc));
            ESP_LOGI(TAG, "incoming firmware %.32s, built %.16s %.16s", desc.version, desc.date,
                     desc.time);
            if (esp_ota_begin(part, OTA_WITH_SEQUENTIAL_WRITES, &ota) != ESP_OK) {
                fail = "Не вдалося почати запис у flash";
                break;
            }
            begun = true;
        }
        if (esp_ota_write(ota, buf, n) != ESP_OK) {
            fail = "Помилка запису у flash";
            break;
        }
        done += n;
    }
    free(buf);

    if (fail) {
        if (begun) {
            esp_ota_abort(ota);
        }
        return fail;
    }
    esp_err_t err = esp_ota_end(ota);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "image check failed: %s", esp_err_to_name(err));
        return err == ESP_ERR_OTA_VALIDATE_FAILED ? "Файл прошивки пошкоджений або неповний"
                                                  : "Не вдалося завершити запис";
    }
    err = esp_ota_set_boot_partition(part);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "set boot partition: %s", esp_err_to_name(err));
        return "Не вдалося вибрати нову прошивку для запуску";
    }
    return NULL;
}

esp_err_t ota_upload_handler(httpd_req_t *req)
{
    if (s_setup_mode) {
        return reply(req, "403 Forbidden", "Оновлення недоступне в режимі налаштування");
    }
    if (s_busy || s_restart_pending) {
        return reply(req, "409 Conflict", "Оновлення вже йде");
    }
    if (notify_is_playing()) {
        return reply(req, "409 Conflict", "Зараз грає звук, спробуйте пізніше");
    }
    /* A non-simple content type makes browsers send a CORS preflight, which this
     * server does not answer, so other sites cannot push firmware through a
     * browser that has the admin credentials cached. */
    char ctype[48];
    if (httpd_req_get_hdr_value_str(req, "Content-Type", ctype, sizeof(ctype)) != ESP_OK ||
        strncmp(ctype, "application/octet-stream", 24) != 0) {
        return reply(req, "415 Unsupported Media Type", "Потрібен Content-Type: application/octet-stream");
    }
    const esp_partition_t *part = esp_ota_get_next_update_partition(NULL);
    if (!part) {
        return reply(req, "500 Internal Server Error",
                     "Немає розділу для оновлення: прошийте один раз по USB з новою таблицею розділів");
    }
    size_t total = req->content_len;
    if (total == 0) {
        return reply(req, "400 Bad Request", "Порожній файл");
    }
    if (total > part->size) {
        return reply(req, "400 Bad Request", "Файл більший за розділ прошивки");
    }

    s_busy = true;
    ESP_LOGI(TAG, "receiving %u bytes into %s", (unsigned)total, part->label);
    const char *fail = receive(req, part, total);
    s_busy = false;
    if (fail && !*fail) {
        return ESP_FAIL; /* client gone: close the socket */
    }
    if (fail) {
        ESP_LOGE(TAG, "update refused: %s", fail);
        return reply(req, "400 Bad Request", fail);
    }

    ESP_LOGI(TAG, "written to %s, restarting", part->label);
    s_restart_pending = true;
    reply(req, "200 OK", "Прошивку записано, перезавантаження…");
    const esp_timer_create_args_t args = {.callback = restart_cb, .name = "ota_restart"};
    esp_timer_handle_t t;
    if (esp_timer_create(&args, &t) != ESP_OK || esp_timer_start_once(t, RESTART_DELAY_US) != ESP_OK) {
        esp_restart();
    }
    return ESP_OK;
}
