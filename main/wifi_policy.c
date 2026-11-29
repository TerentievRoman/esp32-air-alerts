#include "wifi_policy.h"

wifi_policy_out_t wifi_policy_step(const wifi_policy_in_t *in, int64_t ap_delay_us)
{
    wifi_policy_out_t out = {0};
    out.start_ap = !in->ap_on && !in->connected &&
                   (!in->have_ssid || in->now_us - in->down_since_us >= ap_delay_us);
    out.stop_ap = in->ap_on && in->connected &&
                  (in->ap_clients == 0 || in->now_us - in->up_since_us >= WIFI_AP_GRACE_US);
    out.connect = in->have_ssid && !in->connected && !in->connecting && !in->scanning &&
                  in->retry_at_us >= 0 && in->now_us >= in->retry_at_us;
    return out;
}

int64_t wifi_policy_retry_delay_us(bool ap_on, bool fast_retry)
{
    if (fast_retry) {
        return WIFI_FAST_RETRY_US;
    }
    return ap_on ? WIFI_RETRY_AP_US : WIFI_RETRY_US;
}
