#pragma once
/*
 * 1.47" 172x320 ST7789 SPI display: the alert state over the whole screen,
 * the clock, Wi-Fi/MQTT and the alert log (layout in screen.c).
 */
#include "esp_err.h"

/* Starts the display task; does not block. The panel is set up inside the
 * task, and a panel that fails is logged and left dark: the rest of the
 * device keeps working. Without CONFIG_AA_DISPLAY_ENABLE does nothing. */
esp_err_t display_init(void);
