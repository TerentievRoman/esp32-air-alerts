#pragma once
/* Sanity check of the first bytes of an uploaded firmware image: pure logic, host-tested. */
#include <stddef.h>
#include <stdint.h>

#define OTA_CHECK_MIN_LEN 288 /* image header + segment header + esp_app_desc_t */

/* Returns NULL if data starts an app image for chip_id and project; otherwise a
 * Ukrainian message for the user. Fixed offsets: image magic 0xE9 at 0, chip_id
 * (u16 LE) at 12, app descriptor magic 0xABCD5432 (u32 LE) at 32, project_name[32]
 * at 80. data must hold at least len bytes; len < OTA_CHECK_MIN_LEN is rejected. */
const char *ota_check_image(const uint8_t *data, size_t len, uint16_t chip_id, const char *project);
