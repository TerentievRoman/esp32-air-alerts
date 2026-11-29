#include "minitest.h"
#include "wifi_policy.h"

#define DELAY 120000000LL /* 120 s, stand-in for CONFIG_AA_AP_DELAY_S * 1e6 */

/* Disconnected at t=0, SSID saved, nothing running, no retry scheduled. */
static wifi_policy_in_t base(void)
{
    wifi_policy_in_t in = {0};
    in.have_ssid = true;
    in.retry_at_us = -1;
    return in;
}

TEST(no_ssid_opens_ap_at_once) {
    wifi_policy_in_t in = base();
    in.have_ssid = false;
    in.now_us = 0;
    ASSERT_TRUE(wifi_policy_step(&in, DELAY).start_ap);
}
TEST(ap_waits_for_delay) {
    wifi_policy_in_t in = base();
    in.down_since_us = 1000;
    in.now_us = 1000 + DELAY - 1;
    ASSERT_TRUE(!wifi_policy_step(&in, DELAY).start_ap);
    in.now_us = 1000 + DELAY;
    ASSERT_TRUE(wifi_policy_step(&in, DELAY).start_ap);
}
TEST(ap_opens_after_delay_even_while_connecting) {
    wifi_policy_in_t in = base();
    in.connecting = true;
    in.now_us = DELAY;
    ASSERT_TRUE(wifi_policy_step(&in, DELAY).start_ap);
}
TEST(no_start_ap_when_already_on_or_connected) {
    wifi_policy_in_t in = base();
    in.now_us = DELAY * 2;
    in.ap_on = true;
    ASSERT_TRUE(!wifi_policy_step(&in, DELAY).start_ap);
    in.ap_on = false;
    in.connected = true;
    ASSERT_TRUE(!wifi_policy_step(&in, DELAY).start_ap);
}
TEST(ap_closes_when_connected_without_clients) {
    wifi_policy_in_t in = base();
    in.ap_on = true;
    in.connected = true;
    in.ap_clients = 0;
    in.up_since_us = 0;
    in.now_us = 1;
    ASSERT_TRUE(wifi_policy_step(&in, DELAY).stop_ap);
}
TEST(ap_stays_while_client_within_grace) {
    wifi_policy_in_t in = base();
    in.ap_on = true;
    in.connected = true;
    in.ap_clients = 1;
    in.up_since_us = 5000;
    in.now_us = 5000 + WIFI_AP_GRACE_US - 1;
    ASSERT_TRUE(!wifi_policy_step(&in, DELAY).stop_ap);
}
TEST(ap_closes_after_grace_with_client) {
    wifi_policy_in_t in = base();
    in.ap_on = true;
    in.connected = true;
    in.ap_clients = 2;
    in.up_since_us = 5000;
    in.now_us = 5000 + WIFI_AP_GRACE_US;
    ASSERT_TRUE(wifi_policy_step(&in, DELAY).stop_ap);
}
TEST(ap_not_closed_while_disconnected) {
    wifi_policy_in_t in = base();
    in.ap_on = true;
    in.connected = false;
    in.now_us = 10 * DELAY;
    wifi_policy_out_t out = wifi_policy_step(&in, DELAY);
    ASSERT_TRUE(!out.stop_ap && !out.start_ap);
}
TEST(connect_only_when_due) {
    wifi_policy_in_t in = base();
    in.now_us = 10000000;
    in.retry_at_us = -1;
    ASSERT_TRUE(!wifi_policy_step(&in, DELAY).connect);
    in.retry_at_us = in.now_us + 1;
    ASSERT_TRUE(!wifi_policy_step(&in, DELAY).connect);
    in.retry_at_us = in.now_us;
    ASSERT_TRUE(wifi_policy_step(&in, DELAY).connect);
    in.retry_at_us = 0;
    ASSERT_TRUE(wifi_policy_step(&in, DELAY).connect);
}
TEST(no_connect_without_ssid_or_when_busy) {
    wifi_policy_in_t in = base();
    in.now_us = 10000000;
    in.retry_at_us = 0;
    in.have_ssid = false;
    ASSERT_TRUE(!wifi_policy_step(&in, DELAY).connect);
    in.have_ssid = true;
    in.connected = true;
    ASSERT_TRUE(!wifi_policy_step(&in, DELAY).connect);
    in.connected = false;
    in.connecting = true;
    ASSERT_TRUE(!wifi_policy_step(&in, DELAY).connect);
}
TEST(no_connect_while_scanning) {
    wifi_policy_in_t in = base();
    in.now_us = 10000000;
    in.retry_at_us = 0;
    in.scanning = true;
    ASSERT_TRUE(!wifi_policy_step(&in, DELAY).connect);
    in.scanning = false;
    ASSERT_TRUE(wifi_policy_step(&in, DELAY).connect);
}
TEST(retry_delays) {
    ASSERT_EQ_INT(wifi_policy_retry_delay_us(false, false), 3000000);
    ASSERT_EQ_INT(wifi_policy_retry_delay_us(true, false), 30000000);
    ASSERT_EQ_INT(wifi_policy_retry_delay_us(false, true), 500000);
    ASSERT_EQ_INT(wifi_policy_retry_delay_us(true, true), 500000);
}

int main(void) {
    RUN(no_ssid_opens_ap_at_once); RUN(ap_waits_for_delay);
    RUN(ap_opens_after_delay_even_while_connecting); RUN(no_start_ap_when_already_on_or_connected);
    RUN(ap_closes_when_connected_without_clients); RUN(ap_stays_while_client_within_grace);
    RUN(ap_closes_after_grace_with_client); RUN(ap_not_closed_while_disconnected);
    RUN(connect_only_when_due); RUN(no_connect_without_ssid_or_when_busy);
    RUN(no_connect_while_scanning); RUN(retry_delays);
    return MT_RESULT();
}
