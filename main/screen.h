#pragma once
/*
 * What the display shows, laid out from plain data. No ESP-IDF dependencies,
 * so it is tested and previewed on a PC (tests/host/test_screen.c); display.c
 * fills screen_data_t from the other modules.
 */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "alert_log_buf.h"
#include "alert_state.h"
#include "fonts.h"
#include "gfx.h"

#define SCREEN_W 172
#define SCREEN_H 320
#define SCREEN_LOG_MAX 5

typedef struct {
    int64_t now;              /* unix, 0 = clock not synced */
    alert_state_t state;
    int64_t state_since;      /* unix start of the current state, 0 = unknown */
    bool broker_lost;         /* MQTT down longer than AA_BROKER_LOST_SEC */
    int64_t broker_lost_at;   /* unix, 0 = unknown */
    bool wifi_connected;
    char ssid[33];
    char ip[16];
    bool mqtt_connected;
    bool ap;                  /* own access point is on */
    char ap_ssid[33];
    char ap_pass[64];
    bool silence;             /* track 3 or 4 is playing (not a volume test) */
    int ota_percent;          /* -1 none, 0..99 receiving, 100 restarting */
    int log_n;
    alert_log_entry_t log[SCREEN_LOG_MAX]; /* newest first */
} screen_data_t;

typedef enum { SCREEN_STATE, SCREEN_OTA, SCREEN_SETUP, SCREEN_SILENCE } screen_kind_t;

/* An active RED/YELLOW always wins; otherwise OTA, setup, silence, state. */
screen_kind_t screen_pick(const screen_data_t *d);

/* Background colour of the picked screen. */
uint16_t screen_bg(const screen_data_t *d);

/* gfx_begin(g, SCREEN_W, SCREEN_H, screen_bg(d)) and the items of the screen. */
void screen_build(gfx_t *g, const screen_data_t *d);

/* Whether the minute-of-silence screen is on. track: what notify plays now
 * (3/4 = silence tracks); started: uptime (s) when a silence track began,
 * 0 = none; now: uptime (s). On for min_s from the start even after a short
 * track, then while a silence track still plays, never past max_s (no
 * DFPlayer means no end event). Another track ends it at once. */
bool screen_silence_on(int track, int64_t started, int64_t now, int min_s, int max_s);

/* "<1 хв", "23 хв", "1 год 5 хв"; s < 0 counts as 0. */
void screen_duration(int64_t s, char *out, size_t n);

/* "ГГ:ХХ" on the same local day as now, else "ДД.ММ"; ts 0 gives "--:--". */
void screen_when(int64_t ts, int64_t now, char out[6]);

/* Line under the state word: "триває 23 хв", "дрони · триває 2 хв", "з 19:02",
 * "чекаю брокер", "остання відома" or "". */
void screen_state_sub(const screen_data_t *d, char *out, size_t n);
