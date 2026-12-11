#pragma once
/* Firmware update over HTTP into the other A/B slot, with rollback if the new
 * firmware does not reach the MQTT broker in CONFIG_AA_OTA_CONFIRM_SEC. */
#include <stdbool.h>
#include "cJSON.h"
#include "esp_err.h"
#include "esp_http_server.h"

/* Logs the running slot; arms the rollback timer if this is the first boot of
 * a freshly written image (PENDING_VERIFY). Call early in app_main. */
esp_err_t ota_init(void);

/* Idempotent: mark the running image valid and cancel the rollback timer.
 * Called when MQTT connects. Never races the rollback: whichever of the two
 * starts first wins. */
void ota_confirm(void);

/* Upload refused with 403 while on (first-setup access point). */
void ota_set_setup_mode(bool on);

/* POST handler: request body is the raw .bin (Content-Type:
 * application/octet-stream). Writes it to the next slot and restarts after
 * 1.5 s (later if a sound is playing, at most 6 min). Refused with 409 while
 * the running image still waits for confirmation. The caller has already
 * checked auth. */
esp_err_t ota_upload_handler(httpd_req_t *req);

/* Adds "fw":{"version","date","time","sha","pending"} to obj (sha: first 8
 * hex digits of the ELF SHA-256; pending: the running image still waits for
 * the broker to confirm it). */
void ota_status_json(cJSON *obj);

/* -1 no upload, 0..99 receiving, 100 written and waiting for the restart. */
int ota_progress(void);
