#include "ota_check.h"

#include <string.h>

#define IMAGE_MAGIC        0xE9
#define APP_DESC_MAGIC     0xABCD5432u
#define OFF_CHIP_ID        12
#define OFF_APP_DESC_MAGIC 32
#define OFF_PROJECT_NAME   80
#define PROJECT_NAME_LEN   32

const char *ota_check_image(const uint8_t *data, size_t len, uint16_t chip_id, const char *project)
{
    if (len < OTA_CHECK_MIN_LEN) {
        return "Файл замалий для прошивки";
    }
    if (data[0] != IMAGE_MAGIC) {
        return "Це не файл прошивки ESP (потрібен build/air_alert.bin)";
    }
    uint16_t image_chip = (uint16_t)(data[OFF_CHIP_ID] | (data[OFF_CHIP_ID + 1] << 8));
    if (image_chip != chip_id) {
        return "Прошивка зібрана для іншого чипа";
    }
    const uint8_t *m = data + OFF_APP_DESC_MAGIC;
    uint32_t magic = (uint32_t)m[0] | ((uint32_t)m[1] << 8) | ((uint32_t)m[2] << 16) | ((uint32_t)m[3] << 24);
    if (magic != APP_DESC_MAGIC) {
        return "Це не прошивка застосунку (bootloader чи таблиця розділів?)";
    }
    /* project_name is a fixed 32-byte field, not necessarily NUL-terminated. */
    char name[PROJECT_NAME_LEN + 1];
    memcpy(name, data + OFF_PROJECT_NAME, PROJECT_NAME_LEN);
    name[PROJECT_NAME_LEN] = '\0';
    if (strncmp(name, project, PROJECT_NAME_LEN) != 0) {
        return "Прошивка від іншого проєкту";
    }
    return NULL;
}
