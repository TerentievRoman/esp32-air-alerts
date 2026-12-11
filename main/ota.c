#include "ota.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "esp_app_desc.h"
#include "esp_log.h"
#include "esp_ota_ops.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "sdkconfig.h"

#include "notify.h"
#include "ota_check.h"

static const char *TAG = "ota";

#define OTA_CHUNK         4096
#define RESTART_DELAY_US  (1500 * 1000)
#define MAX_RECV_TIMEOUTS 5
/* esp_app_desc_t sits right after the image header (24 B) and the first segment header (8 B). */
#define APP_DESC_OFFSET   32
/* While a sound plays, the post-upload restart is put off and checked again every second. */
#define PLAY_RECHECK_US   (1000 * 1000)
/* Upper bound for that wait: notify.c stops any track after TRACK_MAX_MS (6 min). */
#define PLAY_WAIT_MAX_US  (6LL * 60 * 1000 * 1000)
/* Retry delay for the rollback decision after a failed confirmation. */
#define DECIDE_RETRY_US   (1000 * 1000)

/* What happens to a freshly updated (PENDING_VERIFY) image. ota_confirm() runs
 * in the MQTT task and rollback_cb() in the esp_timer task: each one first
 * claims the decision under s_mux, so a confirmed image is never marked invalid
 * and an image being rolled back is never marked valid. */
typedef enum {
    OTA_UNDECIDED,    /* waiting for the broker */
    OTA_CONFIRMING,   /* ota_confirm() is writing VALID to otadata */
    OTA_CONFIRMED,    /* running image is valid (or was never pending) */
    OTA_ROLLING_BACK, /* rollback_cb() is restarting into the previous image */
} decision_t;

static portMUX_TYPE s_mux = portMUX_INITIALIZER_UNLOCKED;
static volatile decision_t s_decision; /* written under s_mux */
static esp_timer_handle_t s_rollback_timer;
static esp_timer_handle_t s_restart_timer;
static int64_t s_restart_at;            /* when the upload finished */
static volatile bool s_setup_mode;
static volatile bool s_busy;            /* an upload is being received */
static volatile bool s_restart_pending; /* written and waiting for the restart */
static volatile int s_progress = -1;    /* ota_progress() */

/* Moves s_decision from `from` to `to`; false if it was something else. */
static bool decision_move(decision_t from, decision_t to)
{
    taskENTER_CRITICAL(&s_mux);
    bool ok = s_decision == from;
    if (ok) {
        s_decision = to;
    }
    taskEXIT_CRITICAL(&s_mux);
    return ok;
}

static void restart_cb(void *arg)
{
    (void)arg;
    /* Do not cut off an alert that started during the upload. */
    if (notify_is_playing() && esp_timer_get_time() - s_restart_at < PLAY_WAIT_MAX_US) {
        static bool logged;
        if (!logged) {
            ESP_LOGI(TAG, "sound is playing: restart once it ends");
            logged = true;
        }
        if (esp_timer_start_once(s_restart_timer, PLAY_RECHECK_US) == ESP_OK) {
            return;
        }
    }
    esp_restart();
}

static void rollback_cb(void *arg)
{
    (void)arg;
    if (!decision_move(OTA_UNDECIDED, OTA_ROLLING_BACK)) {
        return; /* confirmed, or being confirmed right now */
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
        s_decision = OTA_CONFIRMED;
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
    if (!decision_move(OTA_UNDECIDED, OTA_CONFIRMING)) {
        return; /* already confirmed, or the rollback has started */
    }
    esp_err_t err = running_pending_verify() ? esp_ota_mark_app_valid_cancel_rollback() : ESP_OK;
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "mark valid: %s", esp_err_to_name(err));
        decision_move(OTA_CONFIRMING, OTA_UNDECIDED);
        /* The rollback timer may have fired meanwhile and stepped aside: let it
         * decide again (the next broker connection may still confirm first). */
        if (s_rollback_timer && !esp_timer_is_active(s_rollback_timer)) {
            esp_timer_start_once(s_rollback_timer, DECIDE_RETRY_US);
        }
        return;
    }
    /* Stopped, not deleted: rollback_cb may be running in the esp_timer task
     * right now (it backs off), and the handle must stay valid for it. */
    if (s_rollback_timer) {
        esp_timer_stop(s_rollback_timer);
    }
    decision_move(OTA_CONFIRMING, OTA_CONFIRMED);
    ESP_LOGI(TAG, "new firmware confirmed");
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
    /* true until the broker confirms a freshly updated image; any restart in
     * that window returns to the previous firmware. */
    cJSON_AddBoolToObject(fw, "pending", s_decision != OTA_CONFIRMED);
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
        int pct = (int)((uint64_t)done * 100 / total);
        s_progress = pct > 99 ? 99 : pct;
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
    if (s_decision != OTA_CONFIRMED) {
        /* A second update now would be written over the only known-good slot. */
        return reply(req, "409 Conflict",
                     "Нова прошивка ще чекає підключення до брокера, спробуйте за кілька хвилин");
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
    s_progress = 0;
    ESP_LOGI(TAG, "receiving %u bytes into %s", (unsigned)total, part->label);
    const char *fail = receive(req, part, total);
    s_busy = false;
    s_progress = fail ? -1 : 100;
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
    s_restart_at = esp_timer_get_time();
    const esp_timer_create_args_t args = {.callback = restart_cb, .name = "ota_restart"};
    if (esp_timer_create(&args, &s_restart_timer) != ESP_OK ||
        esp_timer_start_once(s_restart_timer, RESTART_DELAY_US) != ESP_OK) {
        esp_restart();
    }
    return ESP_OK;
}

int ota_progress(void)
{
    return s_progress;
}
