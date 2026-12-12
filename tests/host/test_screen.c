/* Host tests of the display layout. With a directory argument it also writes
 * a PPM preview of every screen there:  build/test_screen /tmp/preview */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "minitest.h"
#include "screen.h"

static gfx_t g;

/* Local Kyiv time -> time_t. */
static int64_t kyiv(int y, int mo, int d, int h, int mi)
{
    struct tm t = { .tm_year = y - 1900, .tm_mon = mo - 1, .tm_mday = d,
                    .tm_hour = h, .tm_min = mi, .tm_isdst = -1 };
    return (int64_t)mktime(&t);
}
#define NOW kyiv(2026, 12, 11, 21, 47)

/* Exact text of one item on the screen. */
static int has_text(const gfx_t *gp, const char *s)
{
    for (size_t i = 0; i < gp->pool_len; i += strlen(gp->pool + i) + 1) {
        if (strcmp(gp->pool + i, s) == 0) return 1;
    }
    return 0;
}

static int fits(const gfx_t *gp);

static screen_data_t base(alert_state_t st)
{
    screen_data_t d;
    memset(&d, 0, sizeof d);
    d.now = NOW;
    d.state = st;
    d.wifi_connected = true;
    strcpy(d.ssid, "SISKI");
    strcpy(d.ip, "192.168.1.57");
    d.mqtt_connected = true;
    d.ota_percent = -1;
    return d;
}

static void add_log(screen_data_t *d, alert_state_t st, int64_t ts, alert_src_t src)
{
    d->log[d->log_n++] = (alert_log_entry_t){ .ts = ts, .state = (uint8_t)st, .src = (uint8_t)src };
}

/* The busiest data for a state: full log in Cyrillic, longest SSID, broker lost. */
static screen_data_t busiest(alert_state_t st)
{
    screen_data_t d = base(st);
    strcpy(d.ssid, "Моя-довга-мережа-1");  /* 32 bytes of UTF-8 */
    strcpy(d.ip, "192.168.100.200");
    d.state_since = NOW - 3 * 3600 - 59 * 60;
    d.broker_lost = st != ALERT_STATE_UNKNOWN;
    d.broker_lost_at = NOW - 600;
    for (int i = 0; i < SCREEN_LOG_MAX; i++) {
        add_log(&d, i % 3 == 0 ? ALERT_STATE_YELLOW : i % 3 == 1 ? ALERT_STATE_RED : ALERT_STATE_CLEAR,
                NOW - 86400 * (i + 1), ALERT_SRC_LOCAL);
    }
    return d;
}

static void sub(const screen_data_t *d, char *b, size_t n) { screen_state_sub(d, b, n); }

TEST(duration_text) {
    char b[32];
    screen_duration(30, b, sizeof b);      ASSERT_EQ_STR(b, "<1 хв");
    screen_duration(23 * 60, b, sizeof b); ASSERT_EQ_STR(b, "23 хв");
    screen_duration(65 * 60, b, sizeof b); ASSERT_EQ_STR(b, "1 год 5 хв");
    screen_duration(-5, b, sizeof b);      ASSERT_EQ_STR(b, "<1 хв");
}

TEST(when_text) {
    char b[6];
    screen_when(kyiv(2026, 12, 11, 19, 2), NOW, b); ASSERT_EQ_STR(b, "19:02");
    screen_when(kyiv(2026, 12, 10, 23, 5), NOW, b); ASSERT_EQ_STR(b, "10.12");
    screen_when(0, NOW, b);                         ASSERT_EQ_STR(b, "--:--");
}

TEST(red_sub) {
    char b[64];
    screen_data_t d = base(ALERT_STATE_RED);
    d.state_since = NOW - 23 * 60;
    sub(&d, b, sizeof b); ASSERT_EQ_STR(b, "триває 23 хв");
}

TEST(yellow_sub) {
    char b[64];
    screen_data_t d = base(ALERT_STATE_YELLOW);
    d.state_since = NOW - 2 * 60;
    sub(&d, b, sizeof b); ASSERT_EQ_STR(b, "дрони · триває 2 хв");
    d.state_since = 0;
    sub(&d, b, sizeof b); ASSERT_EQ_STR(b, "дрони");
}

TEST(clear_sub) {
    char b[64];
    screen_data_t d = base(ALERT_STATE_CLEAR);
    d.state_since = kyiv(2026, 12, 11, 19, 2);
    sub(&d, b, sizeof b); ASSERT_EQ_STR(b, "з 19:02");
    d.state_since = kyiv(2026, 12, 10, 19, 2);
    sub(&d, b, sizeof b); ASSERT_EQ_STR(b, "з 10.12");
}

TEST(unknown_sub) {
    char b[64];
    screen_data_t d = base(ALERT_STATE_UNKNOWN);
    sub(&d, b, sizeof b); ASSERT_EQ_STR(b, "чекаю брокер");
}

TEST(broker_lost_strip) {
    char b[64];
    screen_data_t d = base(ALERT_STATE_RED);
    d.state_since = NOW - 23 * 60;
    d.mqtt_connected = false;
    d.broker_lost = true;
    d.broker_lost_at = kyiv(2026, 12, 11, 21, 31);
    sub(&d, b, sizeof b); ASSERT_EQ_STR(b, "остання відома");
    screen_build(&g, &d);
    ASSERT_TRUE(has_text(&g, "немає брокера з 21:31"));
    d.broker_lost_at = 0;
    screen_build(&g, &d);
    ASSERT_TRUE(has_text(&g, "немає брокера"));
}

TEST(no_clock) {
    char b[64];
    screen_data_t d = base(ALERT_STATE_RED);
    d.now = 0;
    sub(&d, b, sizeof b); ASSERT_EQ_STR(b, "");
    screen_build(&g, &d);
    ASSERT_TRUE(has_text(&g, "--:--"));
    ASSERT_TRUE(has_text(&g, "ТРИВОГА"));
}

TEST(clock_shown) {
    screen_data_t d = base(ALERT_STATE_CLEAR);
    screen_build(&g, &d);
    ASSERT_TRUE(has_text(&g, "21:47"));
    ASSERT_TRUE(has_text(&g, "ВІДБІЙ"));
}

TEST(pick_priority) {
    screen_data_t d = base(ALERT_STATE_RED);
    d.ota_percent = 50;
    ASSERT_EQ_INT(screen_pick(&d), SCREEN_STATE);
    d = base(ALERT_STATE_YELLOW); d.silence = true;
    ASSERT_EQ_INT(screen_pick(&d), SCREEN_STATE);
    d = base(ALERT_STATE_YELLOW); d.ap = true;
    ASSERT_EQ_INT(screen_pick(&d), SCREEN_STATE);
    d = base(ALERT_STATE_CLEAR); d.ota_percent = 50; d.ap = true;
    ASSERT_EQ_INT(screen_pick(&d), SCREEN_OTA);
    d = base(ALERT_STATE_CLEAR); d.ap = true; d.silence = true;
    ASSERT_EQ_INT(screen_pick(&d), SCREEN_SETUP);
    d = base(ALERT_STATE_CLEAR); d.silence = true;
    ASSERT_EQ_INT(screen_pick(&d), SCREEN_SILENCE);
    d = base(ALERT_STATE_UNKNOWN);
    ASSERT_EQ_INT(screen_pick(&d), SCREEN_STATE);
}

TEST(backgrounds) {
    screen_data_t d = base(ALERT_STATE_RED);
    ASSERT_EQ_INT(screen_bg(&d), GFX_RGB(0xd7, 0x26, 0x1e));
    d.state = ALERT_STATE_YELLOW;  ASSERT_EQ_INT(screen_bg(&d), GFX_RGB(0xe0, 0x9a, 0x00));
    d.state = ALERT_STATE_CLEAR;   ASSERT_EQ_INT(screen_bg(&d), GFX_RGB(0x1e, 0x8e, 0x3e));
    d.state = ALERT_STATE_UNKNOWN; ASSERT_EQ_INT(screen_bg(&d), GFX_RGB(0x44, 0x44, 0x44));
    d = base(ALERT_STATE_CLEAR); d.silence = true;
    ASSERT_EQ_INT(screen_bg(&d), GFX_RGB(0x1a, 0x2a, 0x4a));
    d = base(ALERT_STATE_CLEAR); d.ap = true;
    ASSERT_EQ_INT(screen_bg(&d), GFX_RGB(0x22, 0x22, 0x22));
    d = base(ALERT_STATE_CLEAR); d.ota_percent = 10;
    ASSERT_EQ_INT(screen_bg(&d), GFX_RGB(0x22, 0x22, 0x22));
    screen_build(&g, &d);
    ASSERT_EQ_INT(g.bg, GFX_RGB(0x22, 0x22, 0x22));
}

TEST(log_lines) {
    screen_data_t d = base(ALERT_STATE_RED);
    add_log(&d, ALERT_STATE_RED, kyiv(2026, 12, 11, 21, 24), ALERT_SRC_MQTT);
    add_log(&d, ALERT_STATE_CLEAR, 0, ALERT_SRC_LOCAL);
    screen_build(&g, &d);
    ASSERT_TRUE(has_text(&g, "21:24"));
    ASSERT_TRUE(has_text(&g, "Тривога"));
    ASSERT_TRUE(has_text(&g, "Відбій"));
    ASSERT_TRUE(has_text(&g, "кнопка"));
    ASSERT_TRUE(has_text(&g, "--:--"));
    ASSERT_TRUE(has_text(&g, "SISKI · 192.168.1.57"));
}

TEST(log_empty) {
    screen_data_t d = base(ALERT_STATE_CLEAR);
    screen_build(&g, &d);
    ASSERT_TRUE(has_text(&g, "порожній"));
}

TEST(no_wifi) {
    screen_data_t d = base(ALERT_STATE_CLEAR);
    d.wifi_connected = false;
    screen_build(&g, &d);
    ASSERT_TRUE(has_text(&g, "Wi-Fi немає"));
}

TEST(long_ssid) {
    screen_data_t d = busiest(ALERT_STATE_RED);
    screen_build(&g, &d);
    ASSERT_TRUE(!g.overflow);
    int found = 0;
    for (size_t i = 0; i < g.pool_len; i += strlen(g.pool + i) + 1) {
        const char *s = g.pool + i;
        if (strncmp(s, "Моя", strlen("Моя")) == 0) {
            found = 1;
            ASSERT_TRUE(strstr(s, "…") != NULL);
            ASSERT_TRUE(gfx_text_width(&font_s, s) <= 160);
            ASSERT_TRUE(strstr(s, " · 192.168.100.200") != NULL);  /* the SSID is cut, not the IP */
        }
    }
    ASSERT_TRUE(found);
}

TEST(ip_kept_with_ordinary_ssid) {
    screen_data_t d = base(ALERT_STATE_CLEAR);
    strcpy(d.ssid, "TP-Link_5G");
    strcpy(d.ip, "192.168.1.57");
    screen_build(&g, &d);
    int found = 0;
    for (size_t i = 0; i < g.pool_len; i += strlen(g.pool + i) + 1) {
        const char *s = g.pool + i;
        if (strstr(s, "TP-Link") == s) {
            found = 1;
            ASSERT_TRUE(strstr(s, " · 192.168.1.57") != NULL);
            ASSERT_TRUE(gfx_text_width(&font_s, s) <= 160);
        }
    }
    ASSERT_TRUE(found);
}

/* Lines between "Пароль:" and "Відкрийте" joined back together. */
static void shown_password(const gfx_t *gp, char *out, size_t n)
{
    out[0] = '\0';
    int in = 0;
    for (size_t i = 0; i < gp->pool_len; i += strlen(gp->pool + i) + 1) {
        const char *s = gp->pool + i;
        if (strcmp(s, "Відкрийте") == 0) break;
        if (in) strncat(out, s, n - strlen(out) - 1);
        if (strcmp(s, "Пароль:") == 0) in = 1;
    }
}

TEST(longest_ap_password_shown_whole) {
    screen_data_t d = base(ALERT_STATE_UNKNOWN);
    d.ap = true;
    strcpy(d.ap_ssid, "air-alert-fc40");
    memset(d.ap_pass, 'W', 63);  /* WPA maximum, widest ASCII letter */
    d.ap_pass[63] = '\0';
    screen_build(&g, &d);
    char got[128];
    shown_password(&g, got, sizeof got);
    ASSERT_EQ_STR(got, d.ap_pass);
    ASSERT_TRUE(has_text(&g, "192.168.4.1"));
    ASSERT_TRUE(fits(&g));
}

TEST(setup_screen) {
    screen_data_t d = base(ALERT_STATE_UNKNOWN);
    d.ap = true;
    strcpy(d.ap_ssid, "air-alert-fc40");
    strcpy(d.ap_pass, "12345678");
    screen_build(&g, &d);
    ASSERT_TRUE(has_text(&g, "НАЛАШТУВАННЯ"));
    ASSERT_TRUE(has_text(&g, "Wi-Fi: air-alert-fc40"));
    ASSERT_TRUE(has_text(&g, "Пароль: 12345678"));
    ASSERT_TRUE(has_text(&g, "192.168.4.1"));
}

TEST(silence_screen) {
    screen_data_t d = base(ALERT_STATE_CLEAR);
    d.silence = true;
    screen_build(&g, &d);
    ASSERT_TRUE(has_text(&g, "ХВИЛИНА"));
    ASSERT_TRUE(has_text(&g, "МОВЧАННЯ"));
    ASSERT_TRUE(has_text(&g, "09:00–09:01"));
}

/* Silence screen: the whole minute even after a short track, longer only
 * while the anthem plays, never past the cap (no DFPlayer: no end event). */
TEST(silence_minute) {
    /* started 1000; min 60 s, max 120 s */
    ASSERT_TRUE(!screen_silence_on(0, 0, 1000, 60, 120));      /* never started */
    ASSERT_TRUE(screen_silence_on(4, 1000, 1000, 60, 120));
    ASSERT_TRUE(screen_silence_on(0, 1000, 1059, 60, 120));    /* 15 s track over */
    ASSERT_TRUE(!screen_silence_on(0, 1000, 1060, 60, 120));   /* minute over */
    ASSERT_TRUE(screen_silence_on(3, 1000, 1100, 60, 120));    /* anthem still on */
    ASSERT_TRUE(!screen_silence_on(3, 1000, 1120, 60, 120));   /* cap: no end event */
    ASSERT_TRUE(!screen_silence_on(4, 1000, 1200, 60, 120));
    ASSERT_TRUE(!screen_silence_on(1, 1000, 1010, 60, 120));   /* siren took over */
}

TEST(ota_screen) {
    screen_data_t d = base(ALERT_STATE_CLEAR);
    d.ota_percent = 45;
    screen_build(&g, &d);
    ASSERT_TRUE(has_text(&g, "ОНОВЛЕННЯ"));
    ASSERT_TRUE(has_text(&g, "прошивки · 45%"));
    d.ota_percent = 100;
    screen_build(&g, &d);
    ASSERT_TRUE(has_text(&g, "перезапуск…"));
}

static int fits(const gfx_t *gp)
{
    if (gp->overflow) return 0;
    for (int i = 0; i < gp->n; i++) {
        const gfx_item_t *it = &gp->item[i];
        if (it->x < 0 || it->y < 0 || it->x + it->w > SCREEN_W || it->y + it->h > SCREEN_H) {
            printf("  item %d at %d,%d size %dx%d is off the screen\n", i, it->x, it->y, it->w, it->h);
            return 0;
        }
    }
    return 1;
}

/* Texts on the same row (tops less than half a line apart) keep at least 4 px
 * between them. Text items are the ones with a font set. */
static int no_text_overlap(const gfx_t *gp)
{
    for (int i = 0; i < gp->n; i++) {
        const gfx_item_t *a = &gp->item[i];
        if (!a->font) continue;
        for (int j = i + 1; j < gp->n; j++) {
            const gfx_item_t *b = &gp->item[j];
            if (!b->font) continue;
            int dy = a->y > b->y ? a->y - b->y : b->y - a->y;
            int half = (a->h < b->h ? a->h : b->h) / 2;
            if (dy >= half) continue; /* different rows */
            if (a->x + a->w + 4 <= b->x || b->x + b->w + 4 <= a->x) continue;
            printf("  \"%s\" and \"%s\" overlap\n", gp->pool + a->text, gp->pool + b->text);
            return 0;
        }
    }
    return 1;
}

static screen_data_t special(int kind)
{
    screen_data_t d = busiest(ALERT_STATE_CLEAR);
    strcpy(d.ap_ssid, "air-alert-fc40");
    strcpy(d.ap_pass, "abcdefghijklmnopqrstuvwxyz012345");
    if (kind == SCREEN_OTA) d.ota_percent = 99;
    if (kind == SCREEN_SETUP) d.ap = true;
    if (kind == SCREEN_SILENCE) d.silence = true;
    return d;
}

TEST(all_fit) {
    for (int st = ALERT_STATE_UNKNOWN; st <= ALERT_STATE_RED; st++) {
        screen_data_t d = busiest((alert_state_t)st);
        screen_build(&g, &d);
        ASSERT_TRUE(fits(&g));
    }
    for (int k = SCREEN_OTA; k <= SCREEN_SILENCE; k++) {
        screen_data_t d = special(k);
        ASSERT_EQ_INT(screen_pick(&d), k);
        screen_build(&g, &d);
        ASSERT_TRUE(fits(&g));
    }
}

TEST(texts_do_not_overlap) {
    for (int st = ALERT_STATE_UNKNOWN; st <= ALERT_STATE_RED; st++) {
        screen_data_t d = busiest((alert_state_t)st);
        screen_build(&g, &d);
        ASSERT_TRUE(no_text_overlap(&g));
    }
    for (int k = SCREEN_OTA; k <= SCREEN_SILENCE; k++) {
        screen_data_t d = special(k);
        screen_build(&g, &d);
        ASSERT_TRUE(no_text_overlap(&g));
    }
}

static void write_ppm(const screen_data_t *d, const char *dir, const char *name)
{
    static uint16_t px[SCREEN_W * SCREEN_H];
    screen_build(&g, d);
    gfx_render(&g, px, 0, SCREEN_H);
    char path[512];
    snprintf(path, sizeof path, "%s/%s.ppm", dir, name);
    FILE *f = fopen(path, "wb");
    if (!f) { printf("cannot write %s\n", path); mt_failures++; return; }
    fprintf(f, "P6\n%d %d\n255\n", SCREEN_W, SCREEN_H);
    for (int i = 0; i < SCREEN_W * SCREEN_H; i++) {
        uint16_t c = px[i];
        unsigned char rgb[3] = { (c >> 11) * 255 / 31, ((c >> 5) & 63) * 255 / 63, (c & 31) * 255 / 31 };
        fwrite(rgb, 1, 3, f);
    }
    fclose(f);
}

static void previews(const char *dir)
{
    screen_data_t d = base(ALERT_STATE_RED);
    d.state_since = kyiv(2026, 12, 11, 21, 24);
    add_log(&d, ALERT_STATE_RED, kyiv(2026, 12, 11, 21, 24), ALERT_SRC_MQTT);
    add_log(&d, ALERT_STATE_CLEAR, kyiv(2026, 12, 11, 19, 2), ALERT_SRC_MQTT);
    add_log(&d, ALERT_STATE_YELLOW, kyiv(2026, 12, 11, 18, 10), ALERT_SRC_MQTT);
    add_log(&d, ALERT_STATE_CLEAR, kyiv(2026, 12, 10, 7, 15), ALERT_SRC_LOCAL);
    write_ppm(&d, dir, "red");
    screen_data_t y = d;
    y.state = ALERT_STATE_YELLOW;
    y.state_since = NOW - 120;
    y.log[0].state = ALERT_STATE_YELLOW;
    write_ppm(&y, dir, "yellow");
    screen_data_t c = d;
    c.state = ALERT_STATE_CLEAR;
    c.state_since = kyiv(2026, 12, 11, 19, 2);
    c.log[0].state = ALERT_STATE_CLEAR;
    write_ppm(&c, dir, "clear");
    screen_data_t u = base(ALERT_STATE_UNKNOWN);
    u.now = 0;
    u.mqtt_connected = false;
    write_ppm(&u, dir, "unknown");
    screen_data_t b = d;
    b.mqtt_connected = false;
    b.broker_lost = true;
    b.broker_lost_at = kyiv(2026, 12, 11, 21, 31);
    write_ppm(&b, dir, "broker_lost");
    screen_data_t s = c;
    s.silence = true;
    write_ppm(&s, dir, "silence");
    screen_data_t a = base(ALERT_STATE_UNKNOWN);
    a.ap = true;
    a.wifi_connected = false;
    strcpy(a.ap_ssid, "air-alert-fc40");
    strcpy(a.ap_pass, "12345678");
    write_ppm(&a, dir, "setup");
    screen_data_t o = c;
    o.ota_percent = 45;
    write_ppm(&o, dir, "ota");
    write_ppm(&(screen_data_t){ 0 }, dir, "zero");
    screen_data_t z = busiest(ALERT_STATE_RED);
    write_ppm(&z, dir, "busiest");
}

int main(int argc, char **argv) {
    setenv("TZ", "EET-2EEST,M3.5.0/3,M10.5.0/4", 1);
    tzset();
    RUN(duration_text); RUN(when_text);
    RUN(red_sub); RUN(yellow_sub); RUN(clear_sub); RUN(unknown_sub);
    RUN(broker_lost_strip); RUN(no_clock); RUN(clock_shown);
    RUN(pick_priority); RUN(backgrounds);
    RUN(log_lines); RUN(log_empty); RUN(no_wifi); RUN(long_ssid);
    RUN(setup_screen); RUN(silence_screen); RUN(silence_minute); RUN(ota_screen); RUN(all_fit); RUN(texts_do_not_overlap);
    RUN(ip_kept_with_ordinary_ssid); RUN(longest_ap_password_shown_whole);
    if (argc > 1) previews(argv[1]);
    return MT_RESULT();
}
