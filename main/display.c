/* ST7789 display task: reads the other modules once a second, lays the screen
 * out with screen.c and sends it in bands of rows when it changed.
 * Ported from jk-bms-web (display.c). */
#include "display.h"

#include "sdkconfig.h"

#if CONFIG_AA_DISPLAY_ENABLE

#include <string.h>

#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_heap_caps.h"
#include "esp_lcd_panel_io.h"
#include "esp_lcd_panel_ops.h"
#include "esp_lcd_panel_st7789.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"

#include "alert_log.h"
#include "alert_state.h"
#include "clock.h"
#include "mqtt.h"
#include "notify.h"
#include "ota.h"
#include "screen.h"
#include "wifi.h"

static const char *TAG = "display";

#define HOST SPI2_HOST
#define W SCREEN_W
#define H SCREEN_H
/* The controller has 240 columns of memory; the glass shows the middle 172 */
#define X_GAP 34
#define CHUNK_ROWS 10    /* rows per transfer: the buffer is 172 x 10 x 2 = 3.4 KB */
#define REFRESH_MS 1000  /* data is read again this often */

static esp_lcd_panel_handle_t s_panel;
static SemaphoreHandle_t s_done;
static uint16_t *s_buf; /* CHUNK_ROWS full-width rows, DMA-capable */

static bool on_trans_done(esp_lcd_panel_io_handle_t io, esp_lcd_panel_io_event_data_t *e, void *ctx)
{
    BaseType_t woken = pdFALSE;
    xSemaphoreGiveFromISR(s_done, &woken);
    return woken == pdTRUE;
}

/* Sends rows [y, y + rows) from s_buf and waits: s_buf is reused next */
static esp_err_t push(int y, int rows)
{
    esp_err_t err = esp_lcd_panel_draw_bitmap(s_panel, 0, y, W, y + rows, s_buf);
    if (err == ESP_OK) xSemaphoreTake(s_done, portMAX_DELAY);
    return err;
}

static esp_err_t panel_start(void)
{
    spi_bus_config_t bus = {
        .sclk_io_num = CONFIG_AA_DISPLAY_SCLK_GPIO,
        .mosi_io_num = CONFIG_AA_DISPLAY_MOSI_GPIO,
        .miso_io_num = -1,
        .quadwp_io_num = -1,
        .quadhd_io_num = -1,
        .max_transfer_sz = W * CHUNK_ROWS * sizeof(uint16_t),
    };
    esp_err_t err = spi_bus_initialize(HOST, &bus, SPI_DMA_CH_AUTO);
    if (err != ESP_OK) return err;

    s_done = xSemaphoreCreateBinary();
    if (!s_done) return ESP_ERR_NO_MEM;
    esp_lcd_panel_io_handle_t io;
    esp_lcd_panel_io_spi_config_t io_cfg = {
        .cs_gpio_num = CONFIG_AA_DISPLAY_CS_GPIO,
        .dc_gpio_num = CONFIG_AA_DISPLAY_DC_GPIO,
        .spi_mode = 0,
        .pclk_hz = CONFIG_AA_DISPLAY_SPI_MHZ * 1000 * 1000,
        .trans_queue_depth = 4,
        .on_color_trans_done = on_trans_done,
        .lcd_cmd_bits = 8,
        .lcd_param_bits = 8,
    };
    err = esp_lcd_new_panel_io_spi((esp_lcd_spi_bus_handle_t)HOST, &io_cfg, &io);
    if (err != ESP_OK) return err;

    esp_lcd_panel_dev_config_t panel_cfg = {
        .reset_gpio_num = CONFIG_AA_DISPLAY_RST_GPIO,
#if CONFIG_AA_DISPLAY_BGR
        .rgb_ele_order = LCD_RGB_ELEMENT_ORDER_BGR,
#else
        .rgb_ele_order = LCD_RGB_ELEMENT_ORDER_RGB,
#endif
        .data_endian = LCD_RGB_DATA_ENDIAN_LITTLE, /* colours are plain uint16_t */
        .bits_per_pixel = 16,
    };
    if ((err = esp_lcd_new_panel_st7789(io, &panel_cfg, &s_panel)) != ESP_OK ||
        (err = esp_lcd_panel_reset(s_panel)) != ESP_OK ||
        (err = esp_lcd_panel_init(s_panel)) != ESP_OK ||
        /* IPS panels of this kind show inverted colours without it */
        (err = esp_lcd_panel_invert_color(s_panel, CONFIG_AA_DISPLAY_INVERT)) != ESP_OK ||
        (err = esp_lcd_panel_set_gap(s_panel, X_GAP, 0)) != ESP_OK) {
        return err;
    }
    s_buf = heap_caps_malloc(W * CHUNK_ROWS * sizeof(uint16_t), MALLOC_CAP_DMA);
    return s_buf ? ESP_OK : ESP_ERR_NO_MEM;
}

static void collect(screen_data_t *d)
{
    static wifi_status_t ws;

    memset(d, 0, sizeof *d);
    d->now = clock_now();
    d->state = alert_state_get();
    d->log_n = alert_log_latest(d->log, SCREEN_LOG_MAX);
    if (d->log_n > 0 && d->log[0].state == d->state) d->state_since = d->log[0].ts;

    wifi_get_status(&ws);
    d->wifi_connected = ws.connected;
    strlcpy(d->ssid, ws.ssid, sizeof d->ssid);
    strlcpy(d->ip, ws.ip, sizeof d->ip);
    d->ap = ws.ap;
    strlcpy(d->ap_ssid, ws.ap_ssid, sizeof d->ap_ssid);
    strlcpy(d->ap_pass, CONFIG_AA_AP_PASS, sizeof d->ap_pass);

    d->mqtt_connected = mqtt_is_connected();
    int64_t up = esp_timer_get_time() / 1000000;
    int64_t since = mqtt_disconnected_since();
    d->broker_lost = !d->mqtt_connected && since > 0 && up - since >= CONFIG_AA_BROKER_LOST_SEC;
    d->broker_lost_at = d->broker_lost && d->now ? d->now - (up - since) : 0;

    /* A silence track starts the minute; the track itself may be shorter
     * (15 s) or never report its end (no DFPlayer). */
    static int64_t silence_started;
    static int prev_track;
    int track = notify_current_track();
    bool silence_track = track == 3 || track == 4;
    if (silence_track && prev_track != track) silence_started = up;
    else if (track != 0 && !silence_track) silence_started = 0;
    prev_track = track;
    d->silence = screen_silence_on(track, silence_started, up,
                                   CONFIG_AA_SILENCE_SCREEN_SEC, CONFIG_AA_SILENCE_SCREEN_MAX_SEC);
    d->ota_percent = ota_progress();
}

static void display_task(void *arg)
{
    gpio_config_t bl = {
        .mode = GPIO_MODE_OUTPUT,
        .pin_bit_mask = 1ULL << CONFIG_AA_DISPLAY_BL_GPIO,
    };
    gpio_config(&bl);
    gpio_set_level(CONFIG_AA_DISPLAY_BL_GPIO, 0); /* dark until the picture is drawn */

    esp_err_t err = panel_start();
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "ST7789 start failed: %s", esp_err_to_name(err));
        vTaskDelete(NULL);
        return;
    }
    ESP_LOGI(TAG, "ST7789 ready");

    static gfx_t g;
    static screen_data_t d;
    uint32_t last_hash = 0;
    bool shown = false;
    for (;;) {
        collect(&d);
        screen_build(&g, &d);
        uint32_t h = gfx_hash(&g);
        if (!shown || h != last_hash) {
            err = ESP_OK;
            for (int y = 0; y < H && err == ESP_OK; y += CHUNK_ROWS) {
                gfx_render(&g, s_buf, y, CHUNK_ROWS);
                err = push(y, CHUNK_ROWS);
            }
            if (err != ESP_OK) {
                ESP_LOGE(TAG, "draw failed: %s", esp_err_to_name(err));
            } else {
                ESP_LOGD(TAG, "redrawn");
                last_hash = h;
                if (!shown) {
                    esp_lcd_panel_disp_on_off(s_panel, true);
                    gpio_set_level(CONFIG_AA_DISPLAY_BL_GPIO, 1);
                    shown = true;
                    ESP_LOGI(TAG, "first frame shown, %u bytes of stack left",
                             (unsigned)uxTaskGetStackHighWaterMark(NULL));
                }
            }
        }
        vTaskDelay(pdMS_TO_TICKS(REFRESH_MS));
    }
}

esp_err_t display_init(void)
{
    /* Below notify (5): sound always first. Stack measured in jk-bms-web: ~1.1 KB used */
    if (xTaskCreate(display_task, "display", 3072, NULL, 2, NULL) != pdPASS) return ESP_ERR_NO_MEM;
    return ESP_OK;
}

#else

esp_err_t display_init(void)
{
    return ESP_OK;
}

#endif
