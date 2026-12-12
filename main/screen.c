/* Display layout: 172x320 portrait, the whole background in the colour of the
 * alert state, the log on a darker band at the bottom. Pure C, host-tested. */
#include "screen.h"

#include <stdio.h>
#include <string.h>
#include <time.h>

#define MARGIN 4
#define MAX_W (SCREEN_W - 2 * MARGIN)
#define TOP_H 28   /* clock and Wi-Fi/MQTT dots */
#define STRIP_H 22 /* "no broker" strip under the top bar */
#define BAND_Y 194 /* the log band runs from here to the bottom */
#define LOG_STEP 17
#define BLOCK_LINES 10 /* sub lines of the middle block */
#define PASS_LINES 6   /* a 63-character password of the widest letters */

#define C_WHITE GFX_RGB(0xff, 0xff, 0xff)
#define C_DARK GFX_RGB(0x11, 0x11, 0x11)
#define C_GREY GFX_RGB(0xbb, 0xbb, 0xbb)
#define C_BLACK GFX_RGB(0x00, 0x00, 0x00)
#define C_DOT_OK GFX_RGB(0x2e, 0xcc, 0x40)
#define C_DOT_BAD GFX_RGB(0xff, 0x3b, 0x30)
#define C_DOT_YELLOW GFX_RGB(0xff, 0xb0, 0x00)
#define C_RED GFX_RGB(0xd7, 0x26, 0x1e)
#define C_YELLOW GFX_RGB(0xe0, 0x9a, 0x00)
#define C_GREEN GFX_RGB(0x1e, 0x8e, 0x3e)
#define C_UNKNOWN GFX_RGB(0x44, 0x44, 0x44)
#define C_SILENCE GFX_RGB(0x1a, 0x2a, 0x4a)
#define C_PANEL GFX_RGB(0x22, 0x22, 0x22)
#define C_BAR GFX_RGB(0x55, 0x55, 0x55)

screen_kind_t screen_pick(const screen_data_t *d)
{
    if (d->state == ALERT_STATE_RED || d->state == ALERT_STATE_YELLOW) return SCREEN_STATE;
    if (d->ota_percent >= 0) return SCREEN_OTA;
    if (d->ap) return SCREEN_SETUP;
    if (d->silence) return SCREEN_SILENCE;
    return SCREEN_STATE;
}

static uint16_t state_colour(alert_state_t s)
{
    switch (s) {
    case ALERT_STATE_RED: return C_RED;
    case ALERT_STATE_YELLOW: return C_YELLOW;
    case ALERT_STATE_CLEAR: return C_GREEN;
    default: return C_UNKNOWN;
    }
}

uint16_t screen_bg(const screen_data_t *d)
{
    switch (screen_pick(d)) {
    case SCREEN_SILENCE: return C_SILENCE;
    case SCREEN_OTA:
    case SCREEN_SETUP: return C_PANEL;
    default: return state_colour(d->state);
    }
}

/* Every RGB565 channel halved. */
static uint16_t darker(uint16_t c)
{
    return (uint16_t)((((c >> 11) >> 1) << 11) | ((((c >> 5) & 63) >> 1) << 5) | ((c & 31) >> 1));
}

bool screen_silence_on(int track, int64_t started, int64_t now, int min_s, int max_s)
{
    if (started == 0) return false;
    bool silence_track = track == 3 || track == 4;
    if (track != 0 && !silence_track) return false;
    int64_t e = now - started;
    if (e < min_s) return true;
    return silence_track && e < max_s;
}

void screen_duration(int64_t s, char *out, size_t n)
{
    if (s < 60) {
        snprintf(out, n, "<1 хв");
    } else if (s < 3600) {
        snprintf(out, n, "%d хв", (int)(s / 60));
    } else {
        snprintf(out, n, "%d год %d хв", (int)(s / 3600), (int)(s % 3600 / 60));
    }
}

void screen_when(int64_t ts, int64_t now, char out[6])
{
    if (ts == 0) {
        strcpy(out, "--:--");
        return;
    }
    time_t a = (time_t)ts, b = (time_t)now;
    struct tm t, tn;
    localtime_r(&a, &t);
    localtime_r(&b, &tn);
    if (t.tm_year == tn.tm_year && t.tm_yday == tn.tm_yday) {
        snprintf(out, 6, "%02u:%02u", (unsigned)t.tm_hour % 100, (unsigned)t.tm_min % 100);
    } else {
        snprintf(out, 6, "%02u.%02u", (unsigned)t.tm_mday % 100, (unsigned)(t.tm_mon + 1) % 100);
    }
}

void screen_state_sub(const screen_data_t *d, char *out, size_t n)
{
    out[0] = '\0';
    if (d->state == ALERT_STATE_UNKNOWN) {
        snprintf(out, n, "чекаю брокер");
        return;
    }
    if (d->broker_lost) {
        snprintf(out, n, "остання відома");
        return;
    }
    bool known = d->now != 0 && d->state_since != 0;
    char dur[24], when[6];
    switch (d->state) {
    case ALERT_STATE_RED:
        if (known) {
            screen_duration(d->now - d->state_since, dur, sizeof dur);
            snprintf(out, n, "триває %s", dur);
        }
        break;
    case ALERT_STATE_YELLOW:
        if (known) {
            screen_duration(d->now - d->state_since, dur, sizeof dur);
            snprintf(out, n, "дрони · триває %s", dur);
        } else {
            snprintf(out, n, "дрони");
        }
        break;
    case ALERT_STATE_CLEAR:
        if (known) {
            screen_when(d->state_since, d->now, when);
            snprintf(out, n, "з %s", when);
        }
        break;
    default:
        break;
    }
}

static const char *state_word(alert_state_t s)
{
    switch (s) {
    case ALERT_STATE_RED: return "ТРИВОГА";
    case ALERT_STATE_YELLOW: return "ЗАГРОЗА";
    case ALERT_STATE_CLEAR: return "ВІДБІЙ";
    default: return NULL; /* two lines, see draw_state */
    }
}

static const char *log_name(uint8_t s)
{
    switch (s) {
    case ALERT_STATE_RED: return "Тривога";
    case ALERT_STATE_YELLOW: return "Загроза";
    case ALERT_STATE_CLEAR: return "Відбій";
    default: return "?";
    }
}

static uint16_t log_dot(uint8_t s)
{
    switch (s) {
    case ALERT_STATE_RED: return C_DOT_BAD;
    case ALERT_STATE_YELLOW: return C_DOT_YELLOW;
    case ALERT_STATE_CLEAR: return C_DOT_OK;
    default: return C_GREY;
    }
}

/* A status dot with a dark ring, so red still shows on the red background. */
static void dot(gfx_t *g, int cx, int cy, uint16_t c)
{
    gfx_circle(g, cx, cy, 5, C_BLACK);
    gfx_circle(g, cx, cy, 4, c);
}

static void draw_top(gfx_t *g, const screen_data_t *d, uint16_t fg)
{
    char clock[6] = "--:--";
    if (d->now) {
        time_t t = (time_t)d->now;
        struct tm tm;
        localtime_r(&t, &tm);
        snprintf(clock, sizeof clock, "%02u:%02u", (unsigned)tm.tm_hour % 100, (unsigned)tm.tm_min % 100);
    }
    gfx_text(g, MARGIN + 2, 0, &font_m, fg, GFX_LEFT, clock);

    int cy = TOP_H / 2;
    int x = SCREEN_W - MARGIN;
    x -= gfx_text(g, x, cy - font_s.line_h / 2, &font_s, fg, GFX_RIGHT, "MQTT");
    dot(g, x - 8, cy, d->mqtt_connected ? C_DOT_OK : C_DOT_BAD);
    x -= 18;
    x -= gfx_text(g, x, cy - font_s.line_h / 2, &font_s, fg, GFX_RIGHT, "Wi-Fi");
    dot(g, x - 8, cy, d->wifi_connected ? C_DOT_OK : C_DOT_BAD);
}

/* Centred text; if wider than the screen it is cut with "…". */
static void centred(gfx_t *g, int y, const gfx_font_t *f, uint16_t c, const char *s)
{
    char buf[96];
    gfx_ellipsize(f, s, MAX_W, buf, sizeof buf);
    gfx_text(g, SCREEN_W / 2, y, f, c, GFX_CENTER, buf);
}

/* Lines of the middle block: a title (one or two lines) and the lines under it. */
typedef struct {
    const gfx_font_t *title_font;
    const char *title[2];
    int title_n;
    const char *sub[BLOCK_LINES];
    int sub_n;
} block_t;

static void draw_block(gfx_t *g, const block_t *b, int top, int bottom, uint16_t fg)
{
    int h = b->title_n * b->title_font->line_h + b->sub_n * font_s.line_h;
    int y = top + (bottom - top - h) / 2;
    for (int i = 0; i < b->title_n; i++, y += b->title_font->line_h) {
        centred(g, y, b->title_font, fg, b->title[i]);
    }
    for (int i = 0; i < b->sub_n; i++, y += font_s.line_h) {
        centred(g, y, &font_s, fg, b->sub[i]);
    }
}

/* Adds s as one sub line, or as two split at " · " when it is too wide. */
static void add_sub(block_t *b, char *s)
{
    if (!*s) return;
    char *dot_sep = strstr(s, " · ");
    if (gfx_text_width(&font_s, s) > MAX_W && dot_sep) {
        *dot_sep = '\0';
        b->sub[b->sub_n++] = s;
        b->sub[b->sub_n++] = dot_sep + strlen(" · ");
    } else {
        b->sub[b->sub_n++] = s;
    }
}

static void draw_log(gfx_t *g, const screen_data_t *d, uint16_t band)
{
    gfx_rect(g, 0, BAND_Y, SCREEN_W, SCREEN_H - BAND_Y, band);
    int y = BAND_Y + 2;
    gfx_text(g, MARGIN + 2, y, &font_s, C_GREY, GFX_LEFT, "ЖУРНАЛ");
    y += LOG_STEP;
    if (d->log_n == 0) {
        gfx_text(g, MARGIN + 2, y, &font_s, C_GREY, GFX_LEFT, "порожній");
    }
    for (int i = 0; i < d->log_n && i < SCREEN_LOG_MAX; i++, y += LOG_STEP) {
        const alert_log_entry_t *e = &d->log[i];
        char when[6];
        screen_when(e->ts, d->now, when);
        gfx_text(g, MARGIN + 2, y, &font_s, C_GREY, GFX_LEFT, when);
        dot(g, MARGIN + 44, y + font_s.line_h / 2, log_dot(e->state));
        gfx_text(g, MARGIN + 52, y, &font_s, C_WHITE, GFX_LEFT, log_name(e->state));
        if (e->src == ALERT_SRC_LOCAL) {
            gfx_text(g, SCREEN_W - MARGIN, y, &font_s, C_GREY, GFX_RIGHT, "кнопка");
        }
    }
    char net[96], ssid[64], ip[24];
    if (d->wifi_connected) {
        /* the IP is what people look for: cut the SSID, never the IP */
        snprintf(ip, sizeof ip, " · %s", d->ip);
        gfx_ellipsize(&font_s, d->ssid, MAX_W - 4 - gfx_text_width(&font_s, ip), ssid, sizeof ssid);
        snprintf(net, sizeof net, "%s%s", ssid, ip);
    } else {
        snprintf(net, sizeof net, "Wi-Fi немає");
    }
    gfx_text(g, MARGIN + 2, SCREEN_H - font_s.line_h - 1, &font_s, C_GREY, GFX_LEFT, net);
}

static void build_state(gfx_t *g, const screen_data_t *d)
{
    uint16_t bg = state_colour(d->state);
    uint16_t fg = d->state == ALERT_STATE_YELLOW ? C_DARK : C_WHITE;
    draw_top(g, d, fg);

    int top = TOP_H;
    bool strip = d->broker_lost && d->state != ALERT_STATE_UNKNOWN;
    if (strip) {
        char s[48], when[6];
        if (d->broker_lost_at) {
            screen_when(d->broker_lost_at, d->now, when);
            snprintf(s, sizeof s, "немає брокера з %s", when);
        } else {
            snprintf(s, sizeof s, "немає брокера");
        }
        gfx_rect(g, 0, top, SCREEN_W, STRIP_H, C_BLACK);
        centred(g, top + (STRIP_H - font_s.line_h) / 2, &font_s, C_DOT_YELLOW, s);
        top += STRIP_H;
    }

    block_t b = { .title_font = &font_l };
    const char *w = state_word(d->state);
    if (w) {
        b.title[b.title_n++] = w;
    } else {
        b.title[b.title_n++] = "НЕМАЄ";
        b.title[b.title_n++] = "ДАНИХ";
    }
    char sub[64];
    screen_state_sub(d, sub, sizeof sub);
    add_sub(&b, sub);
    draw_block(g, &b, top, BAND_Y, fg);
    draw_log(g, d, darker(bg));
}

static const gfx_font_t *title_font(const char *const *t, int n)
{
    for (int i = 0; i < n; i++) {
        if (gfx_text_width(&font_m, t[i]) > MAX_W) return &font_sb;
    }
    return &font_m;
}

static void build_silence(gfx_t *g, const screen_data_t *d)
{
    draw_top(g, d, C_WHITE);
    block_t b = { .title = { "ХВИЛИНА", "МОВЧАННЯ" }, .title_n = 2, .sub = { "09:00–09:01" }, .sub_n = 1 };
    b.title_font = title_font(b.title, b.title_n);
    draw_block(g, &b, TOP_H, BAND_Y, C_WHITE);
    draw_log(g, d, darker(C_SILENCE));
}

static void build_setup(gfx_t *g, const screen_data_t *d)
{
    draw_top(g, d, C_WHITE);
    block_t b = { .title = { "НАЛАШТУВАННЯ" }, .title_n = 1 };
    b.title_font = title_font(b.title, b.title_n);

    char net[48], pass[80], chunks[PASS_LINES][40];
    snprintf(net, sizeof net, "Wi-Fi: %s", d->ap_ssid);
    b.sub[b.sub_n++] = net;
    snprintf(pass, sizeof pass, "Пароль: %s", d->ap_pass);
    if (gfx_text_width(&font_s, pass) <= MAX_W) {
        b.sub[b.sub_n++] = pass;
    } else {
        /* the password must stay whole: wrap it by characters */
        b.sub[b.sub_n++] = "Пароль:";
        const char *p = d->ap_pass;
        for (int c = 0; c < PASS_LINES && *p && b.sub_n < BLOCK_LINES - 2; c++) {
            size_t len = 0;
            chunks[c][0] = '\0';
            while (p[len] && len < sizeof chunks[c] - 1) {
                memcpy(chunks[c], p, len + 1);
                chunks[c][len + 1] = '\0';
                if (gfx_text_width(&font_s, chunks[c]) > MAX_W) break;
                len++;
            }
            chunks[c][len] = '\0';
            if (len == 0) break;
            b.sub[b.sub_n++] = chunks[c];
            p += len;
        }
    }
    b.sub[b.sub_n++] = "Відкрийте";
    b.sub[b.sub_n++] = "192.168.4.1";
    draw_block(g, &b, TOP_H, SCREEN_H, C_WHITE);
}

static void build_ota(gfx_t *g, const screen_data_t *d)
{
    draw_top(g, d, C_WHITE);
    block_t b = { .title = { "ОНОВЛЕННЯ" }, .title_n = 1 };
    b.title_font = title_font(b.title, b.title_n);
    char line[48];
    int pct = d->ota_percent > 100 ? 100 : d->ota_percent;
    if (pct >= 100) {
        snprintf(line, sizeof line, "перезапуск…");
    } else {
        snprintf(line, sizeof line, "прошивки · %d%%", pct);
    }
    b.sub[b.sub_n++] = line;
    draw_block(g, &b, TOP_H, SCREEN_H, C_WHITE);

    int bar_w = SCREEN_W - 40, bar_y = SCREEN_H / 2 + 40;
    gfx_rect(g, 20, bar_y, bar_w, 6, C_BAR);
    gfx_rect(g, 20, bar_y, bar_w * pct / 100, 6, C_WHITE);
}

void screen_build(gfx_t *g, const screen_data_t *d)
{
    gfx_begin(g, SCREEN_W, SCREEN_H, screen_bg(d));
    switch (screen_pick(d)) {
    case SCREEN_OTA: build_ota(g, d); break;
    case SCREEN_SETUP: build_setup(g, d); break;
    case SCREEN_SILENCE: build_silence(g, d); break;
    default: build_state(g, d); break;
    }
}
