#pragma once
/*
 * Wi-Fi: station on the saved network with its own reconnect supervisor.
 * Without a connection for CONFIG_AA_AP_DELAY_S seconds (or at once when no
 * SSID is saved) the board also opens its access point "air-alert-<id>" at
 * 192.168.4.1 and keeps trying the router in the background (every 30 s).
 * The access point closes when the router is back (60 s later if a phone
 * is still on it).
 */
#include <stdbool.h>
#include <stdint.h>
#include "esp_err.h"

#define WIFI_AP_URL "http://192.168.4.1/"   /* our address on the access point */

typedef struct {
    char ssid[33];     /* network from the settings */
    bool connected;
    char ip[16];       /* our address in that network, empty if not connected */
    int rssi;
    int reason;        /* last wifi_err_reason_t, 0 = none */
    bool ap;           /* our access point is on */
    int ap_clients;
    char ap_ssid[33];
} wifi_status_t;

typedef struct {
    char ssid[33];
    int8_t rssi;
    bool secure;
} wifi_net_t;

/* Both callbacks may block briefly; connected is reported from the event
 * loop task, ap_on from the supervisor task. */
typedef void (*wifi_event_cb_t)(bool connected);
typedef void (*wifi_ap_cb_t)(bool ap_on);

/* netif, default event loop, STA and AP netifs, driver (created once). */
esp_err_t wifi_init(wifi_event_cb_t cb, wifi_ap_cb_t ap_cb);

/* Starts STA with the saved network (may be empty) and the supervisor task.
 * Empty SSID: AP at once (first-setup). */
esp_err_t wifi_start(const char *ssid, const char *pass);

/* Switch to another network without reboot (copies strings). */
void wifi_set_network(const char *ssid, const char *pass);

void wifi_get_status(wifi_status_t *out);

/* Blocking scan (a few seconds). Returns the number of networks written,
 * strongest first, one entry per name; -1 if the radio is busy. */
int wifi_scan(wifi_net_t *out, int max);

bool wifi_is_connected(void);

/* Last 3 bytes of the STA MAC, lowercase hex. */
void wifi_get_device_id(char out[7]);
