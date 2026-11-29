#pragma once
#include <stdbool.h>
#include "esp_err.h"
#include "settings.h"

/* Start the admin web server.
 * setup_mode=true (first setup, no SSID saved): no auth.
 * Otherwise HTTP Basic Auth, user "admin", password s->admin_pass, also
 * through the fallback access point. */
esp_err_t admin_start(settings_t *s, bool setup_mode);

/* Captive portal while our access point is on: DNS answers 192.168.4.1 to
 * everything, OS connectivity probes and unknown URLs redirect to "/".
 * Off: probes and unknown URLs get 404. May be called before admin_start();
 * call from one task only (the Wi-Fi supervisor via wifi_ap_cb_t). */
void admin_set_captive(bool on);
