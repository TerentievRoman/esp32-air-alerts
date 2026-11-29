#include "minitest.h"
#include "ota_check.h"
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define CHIP_C3 5
#define PROJECT "air_alert"

/* Synthetic app image start: header magic, chip id, app desc magic and project name. */
static void make_image(uint8_t *buf, uint16_t chip, uint32_t desc_magic, const char *project)
{
    memset(buf, 0, OTA_CHECK_MIN_LEN);
    buf[0] = 0xE9;
    buf[12] = (uint8_t)(chip & 0xFF);
    buf[13] = (uint8_t)(chip >> 8);
    buf[32] = (uint8_t)(desc_magic);
    buf[33] = (uint8_t)(desc_magic >> 8);
    buf[34] = (uint8_t)(desc_magic >> 16);
    buf[35] = (uint8_t)(desc_magic >> 24);
    strncpy((char *)buf + 80, project, 32);
}

TEST(accepts_synthetic_image) {
    uint8_t buf[OTA_CHECK_MIN_LEN];
    make_image(buf, CHIP_C3, 0xABCD5432u, PROJECT);
    ASSERT_TRUE(ota_check_image(buf, sizeof(buf), CHIP_C3, PROJECT) == NULL);
}
TEST(accepts_longer_than_min) {
    uint8_t buf[OTA_CHECK_MIN_LEN + 100];
    memset(buf, 0xFF, sizeof(buf));
    make_image(buf, CHIP_C3, 0xABCD5432u, PROJECT);
    ASSERT_TRUE(ota_check_image(buf, sizeof(buf), CHIP_C3, PROJECT) == NULL);
}
TEST(rejects_short) {
    uint8_t buf[OTA_CHECK_MIN_LEN];
    make_image(buf, CHIP_C3, 0xABCD5432u, PROJECT);
    ASSERT_EQ_STR(ota_check_image(buf, OTA_CHECK_MIN_LEN - 1, CHIP_C3, PROJECT),
                  "Файл замалий для прошивки");
    ASSERT_EQ_STR(ota_check_image(buf, 0, CHIP_C3, PROJECT), "Файл замалий для прошивки");
}
TEST(rejects_bad_magic) {
    uint8_t buf[OTA_CHECK_MIN_LEN];
    make_image(buf, CHIP_C3, 0xABCD5432u, PROJECT);
    buf[0] = 0x00;
    ASSERT_EQ_STR(ota_check_image(buf, sizeof(buf), CHIP_C3, PROJECT),
                  "Це не файл прошивки ESP (потрібен build/air_alert.bin)");
}
TEST(rejects_other_chip) {
    uint8_t buf[OTA_CHECK_MIN_LEN];
    make_image(buf, 0 /* ESP32 */, 0xABCD5432u, PROJECT);
    ASSERT_EQ_STR(ota_check_image(buf, sizeof(buf), CHIP_C3, PROJECT),
                  "Прошивка зібрана для іншого чипа");
}
TEST(rejects_no_app_desc) {
    uint8_t buf[OTA_CHECK_MIN_LEN];
    make_image(buf, CHIP_C3, 0, PROJECT); /* bootloader-like: 0xE9 but no app desc magic */
    ASSERT_EQ_STR(ota_check_image(buf, sizeof(buf), CHIP_C3, PROJECT),
                  "Це не прошивка застосунку (bootloader чи таблиця розділів?)");
}
TEST(rejects_other_project) {
    uint8_t buf[OTA_CHECK_MIN_LEN];
    make_image(buf, CHIP_C3, 0xABCD5432u, "jk-bms-web");
    ASSERT_EQ_STR(ota_check_image(buf, sizeof(buf), CHIP_C3, PROJECT),
                  "Прошивка від іншого проєкту");
}
TEST(rejects_project_prefix_and_extension) {
    uint8_t buf[OTA_CHECK_MIN_LEN];
    make_image(buf, CHIP_C3, 0xABCD5432u, "air_alert2");
    ASSERT_TRUE(ota_check_image(buf, sizeof(buf), CHIP_C3, PROJECT) != NULL);
    make_image(buf, CHIP_C3, 0xABCD5432u, "air_ale");
    ASSERT_TRUE(ota_check_image(buf, sizeof(buf), CHIP_C3, PROJECT) != NULL);
}
TEST(accepts_full_32_byte_project_name_without_nul) {
    uint8_t buf[OTA_CHECK_MIN_LEN];
    const char *name = "0123456789abcdef0123456789abcdef"; /* 32 chars, no terminator in image */
    make_image(buf, CHIP_C3, 0xABCD5432u, name);
    ASSERT_TRUE(ota_check_image(buf, sizeof(buf), CHIP_C3, name) == NULL);
}

/* Reads the first OTA_CHECK_MIN_LEN bytes of a build artifact; returns 0 if absent. */
static int read_head(const char *path, uint8_t *buf)
{
    FILE *f = fopen(path, "rb");
    if (!f) {
        return 0;
    }
    size_t n = fread(buf, 1, OTA_CHECK_MIN_LEN, f);
    fclose(f);
    return n == OTA_CHECK_MIN_LEN;
}
TEST(accepts_real_build) {
    uint8_t buf[OTA_CHECK_MIN_LEN];
    if (!read_head("../../build/air_alert.bin", buf)) {
        printf("  skipped: ../../build/air_alert.bin not found\n");
        return;
    }
    ASSERT_TRUE(ota_check_image(buf, sizeof(buf), CHIP_C3, PROJECT) == NULL);
}

int main(void) {
    RUN(accepts_synthetic_image); RUN(accepts_longer_than_min); RUN(rejects_short);
    RUN(rejects_bad_magic); RUN(rejects_other_chip); RUN(rejects_no_app_desc);
    RUN(rejects_other_project); RUN(rejects_project_prefix_and_extension);
    RUN(accepts_full_32_byte_project_name_without_nul); RUN(accepts_real_build);
    return MT_RESULT();
}
