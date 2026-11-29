# Weekday Silence Track, Wi-Fi Fallback AP, OTA — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 09:00 plays track 3 on Monday and track 4 on other days; test buttons for all four tracks; Wi-Fi is configurable from the admin page and reachable through a fallback access point; firmware updates are uploaded through the admin page with automatic rollback.

**Architecture:** Pure decision logic (silence track, preemption, Wi-Fi supervisor policy, OTA image check) lives in host-testable `*_calc.c`/`notify_rules.c` files; ESP glue (`wifi.c`, `ota.c`, `admin.c`) calls it. Wi-Fi and OTA are ported from `~/esp/jk-bms-web/main/{wifi,ota}.c` and `ota.sh` (read-only reference), adapted to this project's Basic-auth admin and MQTT-based confirmation.

**Tech Stack:** ESP-IDF v6.1.1, ESP32-C3, esp_http_server, esp_wifi (STA/APSTA), esp_ota_ops, host tests in `tests/host` (`make -C tests/host test`).

**Spec:** `docs/superpowers/specs/2026-11-29-silence-wifi-ota-design.md`

## Global Constraints

- Build: `. ~/esp/esp-idf/export.sh && idf.py build` with no errors and no new warnings in `main/`.
- Host tests: `make -C tests/host test` all pass after every task.
- One module = one `.c/.h` pair, `xxx_init()`/own `TAG`, errors via `esp_err_t`; pins/params only in `main/Kconfig.projbuild`.
- Comments in one language per file (existing files are English).
- `dfplayer.*` API is not changed.
- No secrets in git: Wi-Fi password `DNZ_197_3` only in local `sdkconfig`; `Kconfig.projbuild` defaults for SSID/password stay `""`.
- Admin page always requires Basic auth (user `admin`) except first-setup mode (no SSID saved), including through the fallback AP.
- Tracks: 1 `air-alerts.mp3`, 2 `air-alerts-done.mp3`, 3 `silence_himn.mp3` (09:00 Mon), 4 `silence.mp3` (09:00 Tue–Sun).
- Commits: small, English imperative subject, end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never commit `sdkconfig`, `build/`.
- Flash only the main board, by `/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_AC:A7:04:BD:FC:40-if00`. Ask the user before flashing the second board (`AC:A7:04:BD:A1:0C`).
- Work on branch `silence-wifi-ota` created from the current `device-ack` HEAD.

## Review Focus

- Wi-Fi password typed wrong in the admin: device must keep retrying and open the fallback AP after `CONFIG_AA_AP_DELAY_S`, never get stuck without AP and without network → Task 3 test `ap_opens_after_delay_even_while_connecting`.
- Router back while a phone is on the AP: AP stays 60 s, then closes even if the phone stays → Task 3 test `ap_closes_after_grace_with_client`.
- Upload of a wrong file (`bootloader.bin`, `partition-table.bin`, jk-bms-web `.bin`, truncated file) must be refused before anything is written → Task 6 tests.
- Upload while the siren plays → 409, nothing written → Task 7 step.
- New firmware without broker for 300 s rolls back; with broker it is kept and does not roll back on a later reboot → Task 7 manual check.

---

### Task 1: Weekday silence track and track 4 rules

**Files:**
- Modify: `main/notify_rules.h`, `main/notify_rules.c`
- Modify: `main/silence.c`, `main/silence.h` (comment), `main/notify.c:23` (`TRACK_MAX 4`), `main/notify.h` (comments 1..4)
- Modify: `main/Kconfig.projbuild` (`AA_SILENCE_ENABLE` prompt: `"Play 09:00 Kyiv: Mon anthem (track 3), other days track 4"`)
- Test: `tests/host/test_notify_rules.c`

**Interfaces:**
- Produces: `int notify_silence_track(int tm_wday);` — `tm_wday` as in `struct tm` (0 = Sunday); returns 3 for 1 (Monday), else 4.
- Produces: `TRACK_MAX == 4`; `notify_play`/`notify_test_volume` accept 1..4.

- [ ] **Step 1: Write failing tests** in `tests/host/test_notify_rules.c`:

```c
TEST(monday_plays_anthem) { ASSERT_EQ_INT(notify_silence_track(1), 3); }
TEST(other_days_play_short_silence) {
    int days[] = { 0, 2, 3, 4, 5, 6 };
    for (int i = 0; i < 6; i++) ASSERT_EQ_INT(notify_silence_track(days[i]), 4);
}
TEST(track4_interrupted_only_by_alert) {
    ASSERT_TRUE(notify_can_preempt(4, 1));
    ASSERT_TRUE(!notify_can_preempt(4, 2));
    ASSERT_TRUE(!notify_can_preempt(4, 3));
    ASSERT_EQ_INT(notify_sound_decision(4, 4), SOUND_IGNORE);
}
TEST(silence_tracks_do_not_interrupt_alert_or_clear) {
    ASSERT_EQ_INT(notify_sound_decision(1, 4), SOUND_DEFER);
    ASSERT_EQ_INT(notify_sound_decision(2, 4), SOUND_DEFER);
    ASSERT_EQ_INT(notify_sound_decision(3, 4), SOUND_DEFER);
}
```

- [ ] **Step 2:** `make -C tests/host test` → FAIL (`notify_silence_track` undeclared).
- [ ] **Step 3:** Add `notify_silence_track`; in `notify_can_preempt` add `case 4:` same as `case 3:`; update the header comment on tracks. In `silence.c` `fire()`: `localtime_r` of `clock_now()`, play `notify_silence_track(t.tm_wday)`; log line `"09:00: track %d"`; remove `SILENCE_TRACK`. Set `TRACK_MAX 4` in `notify.c`.
- [ ] **Step 4:** `make -C tests/host test` → PASS; `idf.py build` → OK.
- [ ] **Step 5: Commit** `Play anthem at 09:00 on Mondays and track 4 on other days`.

### Task 2: Test buttons and volume test for four tracks; docs for tracks

**Files:**
- Modify: `main/admin.c` (`h_test`, `h_volume_test`: range 1..4, error text `"track 1..4"` / `"track 1..4, vol 0..30"`)
- Modify: `main/admin_page.h` (section «Перевірка звуку», `<select id="tt">`)
- Modify: `CLAUDE.md` (tracks table, `notify.*` bullet), `README.md` (tracks table line 90–94, behaviour table line 150, preemption table line 158, text at 5, 181, 215)

**Interfaces:** Consumes Task 1 (`notify_play`/`notify_test_volume` accept 4).

- [ ] **Step 1:** Buttons, one per track, label = meaning + file:
  `Тривога · air-alerts.mp3`, `Відбій · air-alerts-done.mp3`, `09:00 пн · silence_himn.mp3`, `09:00 вт–нд · silence.mp3` (calling `t(1..4)`). Select options: `1 Тривога`, `2 Відбій`, `3 09:00 пн`, `4 09:00 вт–нд`.
- [ ] **Step 2:** Docs: tracks table with the four files; the card source folder `~/Downloads/Telegram Desktop/alert/`; preemption: track 4 behaves like 3.
- [ ] **Step 3:** `idf.py build` OK; flash main board; `curl -u admin:PASS -X POST 'http://<ip>/test?track=4'` → `ok` and track 4 plays; `track=5` → 400.
- [ ] **Step 4: Commit** `Add test buttons for all four tracks`.

### Task 3: Wi-Fi supervisor policy (pure)

**Files:**
- Create: `main/wifi_policy.c`, `main/wifi_policy.h`
- Test: `tests/host/test_wifi_policy.c`; Modify `tests/host/Makefile` (`SRCS_test_wifi_policy := $(MAIN)/wifi_policy.c`)

**Interfaces:**
- Produces:

```c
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
```

  Constants in `wifi_policy.h`: `WIFI_RETRY_US 3000000`, `WIFI_RETRY_AP_US 30000000`, `WIFI_FAST_RETRY_US 500000`, `WIFI_AP_GRACE_US 60000000`. Semantics exactly as `jk-bms-web/main/wifi.c` `supervisor_task`: start_ap if `!ap_on && !connected && (!have_ssid || now - down_since >= delay)`; stop_ap if `ap_on && connected && (ap_clients == 0 || now - up_since >= grace)`; connect if `have_ssid && !connected && !connecting && !scanning && retry_at >= 0 && now >= retry_at`.

- [ ] **Step 1: Write failing tests:** `no_ssid_opens_ap_at_once`, `ap_waits_for_delay` (delay−1 µs → no AP, delay → AP), `ap_opens_after_delay_even_while_connecting` (connecting=true, delay passed → start_ap), `ap_closes_when_connected_without_clients`, `ap_stays_while_client_within_grace`, `ap_closes_after_grace_with_client`, `connect_only_when_due` (retry_at −1 / future / past), `no_connect_while_scanning`, `retry_delays` (3 s; 30 s with AP; 0.5 s fast even with AP).
- [ ] **Step 2:** `make -C tests/host test` → FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** `make -C tests/host test` → PASS.
- [ ] **Step 5: Commit** `Add pure Wi-Fi supervisor policy with host tests`.

### Task 4: Wi-Fi module with fallback AP; captive portal while AP is on

**Files:**
- Rewrite: `main/wifi.c`, `main/wifi.h`
- Modify: `main/main.c` (startup), `main/admin.c`, `main/admin.h` (captive redirects + DNS toggled at runtime), `main/CMakeLists.txt` (`wifi_policy.c`)
- Modify: `main/Kconfig.projbuild` (menu "Wi-Fi and admin": `AA_AP_DELAY_S` int "Seconds without Wi-Fi before the fallback AP opens", range 30 3600, default 180)
- Local only: `sdkconfig` — `CONFIG_AA_WIFI_SSID="DNZ_197_3"`, `CONFIG_AA_WIFI_PASS` = the password the user gave in the conversation (set via `idf.py menuconfig` or editing `sdkconfig`; never in a tracked file)

**Interfaces:**
- Consumes: Task 3 `wifi_policy_step`, `wifi_policy_retry_delay_us`.
- Produces (`wifi.h`):

```c
typedef struct {
    char ssid[33]; bool connected; char ip[16]; int rssi;
    int reason;        /* last wifi_err_reason_t, 0 = none */
    bool ap; int ap_clients; char ap_ssid[33];
} wifi_status_t;
typedef struct { char ssid[33]; int8_t rssi; bool secure; } wifi_net_t;
typedef void (*wifi_event_cb_t)(bool connected);
typedef void (*wifi_ap_cb_t)(bool ap_on);

esp_err_t wifi_init(wifi_event_cb_t cb, wifi_ap_cb_t ap_cb);
/* Starts STA with the saved network (may be empty) and the supervisor task.
 * Empty SSID: AP at once (first-setup). */
esp_err_t wifi_start(const char *ssid, const char *pass);
/* Switch to another network without reboot (copies strings). */
void wifi_set_network(const char *ssid, const char *pass);
void wifi_get_status(wifi_status_t *out);
int  wifi_scan(wifi_net_t *out, int max);   /* -1 busy; strongest first, unique */
bool wifi_is_connected(void);
void wifi_get_device_id(char out[7]);
```

  AP name stays `air-alert-<id>`, password `CONFIG_AA_AP_PASS`, channel 1, `max_connection` 2; DHCP option 114 = `http://192.168.4.1/`. Do not port jk's TX-power limit.
- Produces (`admin.h`): `esp_err_t admin_start(settings_t *s, bool setup_mode);` and `void admin_set_captive(bool on);` — `setup_mode` = no auth (only when no SSID saved); captive = DNS server + probe redirects + 404 redirect, toggled by `wifi_ap_cb_t` (register probe handlers once; they redirect only while captive is on, otherwise 404).

- [ ] **Step 1:** Port jk `wifi.c` onto this API, using `wifi_policy_step` in the supervisor (500 ms tick) and `wifi_policy_retry_delay_us` on disconnect. `s_cb(true)` on GOT_IP, `s_cb(false)` on loss, as now.
- [ ] **Step 2:** `main.c`: always `wifi_start(settings.wifi_ssid, settings.wifi_pass)`; setup mode = `!settings_has_wifi()` → `admin_start(.., true)`, LED 2 Hz, no `mqtt_expect()`; otherwise `mqtt_expect()` + `admin_start(.., false)`. `ap_cb` → `admin_set_captive(on)`; log AP on/off.
- [ ] **Step 3:** Set default network in local `sdkconfig`; confirm `git status` does not list `sdkconfig`.
- [ ] **Step 4:** `idf.py build` OK, flash main board. Manual checks, all on the main board:
  - normal boot connects to the saved network; no AP (`/status` reachable via router);
  - change SSID to a non-existent one (via `curl` to `/save` or NVS) → after ~180 s `air-alert-bdfc40` appears; phone joins, browser `http://192.168.4.1/` asks for the admin password; router retried every 30 s (log);
  - restore network → AP closes (≤60 s with phone on it).
- [ ] **Step 5: Commit** `Open a fallback access point when Wi-Fi is lost`.

### Task 5: Wi-Fi section in the admin page

**Files:**
- Modify: `main/admin.c`, `main/admin_page.h`, `main/settings.h/.c` only if a helper is needed (`settings_save` already stores all fields)

**Interfaces:**
- Consumes: Task 4 `wifi_get_status`, `wifi_scan`, `wifi_set_network`.
- Produces routes (all Basic auth except setup mode):
  - `GET /wifi` → `{"ssid","connected","ip","rssi","reason","ap","ap_clients","ap_ssid"}`
  - `GET /wifi/scan` → `[{"ssid","rssi","secure"}]` up to 20; 503 `"Зайнято, спробуйте ще раз"` when `wifi_scan` returns −1
  - `POST /wifi` form `ssid`, `wpass`: SSID 1..32 bytes; password empty or 8..63 bytes else 400 with Ukrainian text. Empty password + same SSID = keep old password; empty + other SSID = open network. Saves via `settings_save`. Setup mode → reply `"Збережено, перезавантаження…"` and `restart_soon()`; normal → `wifi_set_network()` and reply `"Підключаюсь до «SSID»…"`.
  - Remove `ssid`/`wpass` from the general form and from `h_save` (`take()` for them deleted; other fields unchanged). `max_uri_handlers` ≥ 24.

- [ ] **Step 1:** Endpoints as above. Pure check of the POST fields (`ssid` length, password length, keep/open rule) as `bool admin_wifi_form(const char *body, const char *old_ssid, const char *old_pass, char ssid[33], char pass[65], const char **err)` in `admin_form.c`.
- [ ] **Step 2: Failing host tests** in `tests/host/test_admin_form.c`: `wifi_form_same_ssid_empty_pass_keeps_old`, `wifi_form_new_ssid_empty_pass_is_open`, `wifi_form_short_pass_rejected` (7 chars), `wifi_form_long_pass_rejected` (64), `wifi_form_empty_ssid_rejected`, `wifi_form_url_decoding` (`DNZ_197_3` and a `+`/`%20` SSID).
- [ ] **Step 3:** Implement until `make -C tests/host test` passes.
- [ ] **Step 4:** Page section «Wi-Fi» (above «Налаштування»): status line (мережа, підключено/ні, IP, сигнал дБм, причина словами: 2/4/15/204 → «неправильний пароль», 201 → «мережу не знайдено», інші → «код N»; «точка доступу ввімкнена»), «Знайти мережі» list (click fills SSID, 🔒 for secure), SSID + password fields, «Підключитись». Poll `/wifi` with `/status` every 5 s.
- [ ] **Step 5:** `idf.py build`, flash main board; scan lists networks; switching to the same network with an empty password keeps it connected; wrong password → status shows «неправильний пароль», AP appears after 180 s.
- [ ] **Step 6: Commit** `Add Wi-Fi section to the admin page: scan, status, connect without reboot`.

### Task 6: OTA image check (pure)

**Files:**
- Create: `main/ota_check.c`, `main/ota_check.h`
- Test: `tests/host/test_ota_check.c`; Makefile `SRCS_test_ota_check := $(MAIN)/ota_check.c`

**Interfaces:**
- Produces:

```c
#define OTA_CHECK_MIN_LEN 288   /* image header + segment header + esp_app_desc_t */
/* NULL if data starts an app image for chip_id and project; else a Ukrainian
 * message for the user. Offsets: magic 0xE9 at 0, chip_id (u16 LE) at 12,
 * app desc magic 0xABCD5432 (u32 LE) at 32, project_name[32] at 80. */
const char *ota_check_image(const uint8_t *data, size_t len, uint16_t chip_id, const char *project);
```

  Messages (same as jk, file name adapted): `"Файл замалий для прошивки"`, `"Це не файл прошивки ESP (потрібен build/air_alert.bin)"`, `"Прошивка зібрана для іншого чипа"`, `"Це не прошивка застосунку (bootloader чи таблиця розділів?)"`, `"Прошивка від іншого проєкту"`.

- [ ] **Step 1: Failing tests:** `accepts_real_build` (read the first 288 bytes of `../../build/air_alert.bin` if present, else skip with a message; chip 5 = ESP32-C3, project `air_alert`), and synthetic buffers: `rejects_short`, `rejects_bad_magic`, `rejects_other_chip`, `rejects_no_app_desc` (bootloader-like: 0xE9 but no 0xABCD5432), `rejects_other_project` (`jk-bms-web`).
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `Add firmware image check for OTA uploads`.

### Task 7: OTA module, A/B partitions, admin section

**Files:**
- Create: `main/ota.c`, `main/ota.h`
- Modify: `main/admin.c` (route, version in `/status`), `main/admin_page.h`, `main/mqtt.c` (`MQTT_EVENT_CONNECTED` → `ota_confirm()`), `main/main.c` (`ota_init()` early), `main/notify.h/.c` (`bool notify_is_playing(void)` from `s_playing`), `main/CMakeLists.txt` (`ota.c`, `ota_check.c`; `PRIV_REQUIRES` add `app_update esp_app_format`)
- Commit the already prepared: `partitions.csv`, `sdkconfig.defaults` (`CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=y`), `main/Kconfig.projbuild` (`AA_OTA_CONFIRM_SEC`, default 300)

**Interfaces:**
- Consumes: Task 6 `ota_check_image`; `notify_is_playing`.
- Produces (`ota.h`):

```c
esp_err_t ota_init(void);           /* arms the CONFIG_AA_OTA_CONFIRM_SEC timer if PENDING_VERIFY */
void ota_confirm(void);             /* idempotent; mark valid, cancel timer */
esp_err_t ota_upload_handler(httpd_req_t *req);  /* caller already checked auth */
```

- [ ] **Step 1:** Port `jk-bms-web/main/ota.c` upload: 4 KB chunks, first chunk checked with `ota_check_image(buf, n, CONFIG_IDF_FIRMWARE_CHIP_ID, esp_app_get_description()->project_name)`, `esp_ota_begin(next, OTA_WITH_SEQUENTIAL_WRITES)`, `esp_ota_end`, `esp_ota_set_boot_partition`, 200 `"Прошивку записано, перезавантаження…"`, restart after 1.5 s. Refuse: setup mode → 403 `"Оновлення недоступне в режимі налаштування"`; `notify_is_playing()` → 409 `"Зараз грає звук, спробуйте пізніше"`; upload already running → 409 `"Оновлення вже йде"`; `content_len` > partition size → 400. Any failure: `esp_ota_abort`.
- [ ] **Step 2:** Rollback timer: on expiry log `"no broker in %d s: rolling back"` and `esp_ota_mark_app_invalid_rollback_and_reboot()`.
- [ ] **Step 3:** `/status` adds `"uptime_s"` and `"fw":{"version","date","time","sha"}` (`esp_app_get_description()`, sha = first 8 hex of `app_elf_sha256`). Page: version line under status; section «Оновлення прошивки»: `<input type=file accept=".bin">`, button, `<progress>`, message; XHR `POST /ota` with `Content-Type: application/octet-stream`; after 200 poll `/status` every 2 s up to 180 s and show «Працює версія X» or «Нова прошивка не запустилась, повернулась попередня (X)».
- [ ] **Step 4:** `idf.py build` OK; `idf.py -p <main board by-id> flash` (no `erase-flash`: NVS at 0x9000 is kept; bootloader, partition table and otadata are written). Check log: settings kept (connects to saved Wi-Fi, MQTT), running partition `ota_0`.
- [ ] **Step 5:** Manual OTA checks on the main board:
  - upload `build/air_alert.bin` (bump nothing; just rebuild) via page → reboots into `ota_1`, after MQTT connect log `"new firmware confirmed"`; reboot again → stays on `ota_1`;
  - upload `build/bootloader/bootloader.bin` → 400 with message, device keeps running;
  - press `/test?track=1`, upload during playback → 409;
  - rollback: temporarily set MQTT URI to a bad host via admin, upload → after 300 s device returns to the previous slot (log), then restore URI.
- [ ] **Step 6: Commit** `Add firmware update from the admin page with A/B slots and rollback`.

### Task 8: `ota.sh`, docs, final verification

**Files:**
- Create: `ota.sh` (executable)
- Modify: `CLAUDE.md`, `README.md`

- [ ] **Step 1:** Port `jk-bms-web/ota.sh`: `BIN=build/air_alert.bin`, project check `air_alert`, host from arg or `AIR_ALERT_HOST` (no hostname discovery: IP required if not given → error with hint), status from `GET /status` (`uptime_s`, `fw.version`, `fw.sha`; new firmware = uptime below elapsed time and `fw.sha` matches the build), auth via a curl header file `Authorization: Basic …` built from `AA_ADMIN_PASS` env or interactive prompt (never on the command line), wait ≤ 360 s (rollback window 300 s).
- [ ] **Step 2:** Docs: `CLAUDE.md` — module list (`wifi_policy.*`, `ota.*`, `ota_check.*`), tracks table, Wi-Fi fallback AP, OTA (first USB flash once per board, then `./ota.sh <ip>` or admin page), «якщо віконце не відкрилось, відкрийте http://192.168.4.1/ у браузері», default network only in local `sdkconfig`. `README.md` same for the user.
- [ ] **Step 3:** `make -C tests/host test` PASS; `idf.py build` no new warnings; `./ota.sh <main board ip>` → «Готово: плата працює на …».
- [ ] **Step 4: Commit** `Add ota.sh and document Wi-Fi fallback and OTA`.
- [ ] **Step 5:** Ask the user whether to USB-flash the second board (`AC:A7:04:BD:A1:0C`).
