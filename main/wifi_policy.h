#pragma once
/* Wi-Fi supervisor decisions: pure logic, host-tested. */
#include <stdbool.h>
#include <stdint.h>

#define WIFI_RETRY_US      3000000   /* reconnect pause in normal mode */
#define WIFI_RETRY_AP_US   30000000  /* ...while the AP is on: each try hops channels and drops phones */
#define WIFI_FAST_RETRY_US 500000    /* settings just changed: retry soon even with the AP on */
#define WIFI_AP_GRACE_US   60000000  /* AP stays this long after connecting if a client is attached */

typedef struct {
    int64_t now_us;
    bool have_ssid, connected, connecting, scanning, ap_on;
    int64_t down_since_us;   /* lost connection (or boot) */
    int64_t up_since_us;     /* last GOT_IP */
    int ap_clients;
    int64_t retry_at_us;     /* -1 = none scheduled */
} wifi_policy_in_t;

typedef struct { bool start_ap, stop_ap, connect; } wifi_policy_out_t;

/* ap_delay_us = CONFIG_AA_AP_DELAY_S * 1e6 */
wifi_policy_out_t wifi_policy_step(const wifi_policy_in_t *in, int64_t ap_delay_us);

/* Delay before the next connect after a disconnect. */
int64_t wifi_policy_retry_delay_us(bool ap_on, bool fast_retry);
