#!/usr/bin/env bash
# Builds the firmware and uploads it to the board over Wi-Fi.
#
#   ./ota.sh 192.168.1.50            build, then update the board at this address
#   ./ota.sh --no-build 192.168.1.50 upload the existing build/air_alert.bin as is
#
# Address can also come from AIR_ALERT_HOST, the admin password from
# AA_ADMIN_PASS; otherwise the password is asked for. The first flash of a
# board (A/B partition table) must be done once over USB: idf.py flash.
set -euo pipefail

cd "$(dirname "$0")"
BIN=build/air_alert.bin
PROJECT=air_alert
WAIT_S=360 # longer than the 300 s rollback window

red() { printf '\033[31m%s\033[0m\n' "$*" >&2; }
green() { printf '\033[32m%s\033[0m\n' "$*"; }
die() { red "$*"; exit 1; }

build=1
host="${AIR_ALERT_HOST:-}"
for arg in "$@"; do
    case "$arg" in
        --no-build) build=0 ;;
        -h|--help) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        -*) die "Невідомий параметр: $arg (див. ./ota.sh --help)" ;;
        *) host="$arg" ;;
    esac
done
[ -n "$host" ] || die "Вкажіть адресу плати: ./ota.sh 192.168.x.x (або AIR_ALERT_HOST=192.168.x.x). IP видно в адмінці чи в лозі idf.py monitor"

command -v curl >/dev/null || die "Потрібен curl: sudo apt install curl"
command -v python3 >/dev/null || die "Потрібен python3"
command -v base64 >/dev/null || die "Потрібен base64 (coreutils)"

# ---- 1. Build ----
if [ "$build" = 1 ]; then
    if ! command -v idf.py >/dev/null; then
        export_sh="${IDF_PATH:-$HOME/esp/esp-idf}/export.sh"
        [ -f "$export_sh" ] || die "Не знайдено ESP-IDF ($export_sh). Задайте IDF_PATH або виконайте . ~/esp/esp-idf/export.sh"
        echo "Завантаження середовища ESP-IDF…"
        # shellcheck disable=SC1090
        . "$export_sh" >/dev/null 2>&1
    fi
    [ -f sdkconfig ] || die "Немає sdkconfig: спершу idf.py set-target esp32c3, menuconfig і перша прошивка по USB"
    echo "Збірка…"
    if ! idf.py build >build.log 2>&1; then
        tail -n 30 build.log >&2
        die "Збірка не вдалася, повний лог: build.log"
    fi
fi
[ -f "$BIN" ] || die "Немає $BIN: зберіть проєкт (idf.py build)"

# Version, project and ELF hash from the esp_app_desc_t inside the .bin
read -r new_ver new_proj new_sha < <(python3 -I - "$BIN" <<'EOF'
import struct, sys
d = open(sys.argv[1], "rb").read(288)
if len(d) < 288 or d[0] != 0xE9 or struct.unpack_from("<I", d, 32)[0] != 0xABCD5432:
    print("- - -"); sys.exit()
s = lambda o, n: d[o:o + n].split(b"\0")[0].decode(errors="replace") or "-"
print(s(48, 32), s(80, 32), d[176:208].hex())
EOF
)
[ "$new_sha" != "-" ] || die "$BIN не схожий на прошивку ESP"
[ "$new_proj" = "$PROJECT" ] || die "$BIN належить іншому проєкту ($new_proj)"

# ---- 2. Password ----
# Basic auth header goes through a file, so the password never shows up in the process list
headers="$(mktemp)"
resp="$(mktemp)"
trap 'rm -f "$headers" "$resp"' EXIT
chmod 600 "$headers"
pass="${AA_ADMIN_PASS:-}"
if [ -z "$pass" ]; then
    read -rsp "Пароль адміністратора (користувач admin): " pass
    echo
fi
printf 'Authorization: Basic %s\n' "$(printf 'admin:%s' "$pass" | base64 | tr -d '\n')" >"$headers"
unset pass

# ---- 3. Board status ----
# Prints "<uptime_s> <version> <sha> <pending>" from /status (pending: 1, 0, or ? on
# firmware that does not report it); exit 2 on a wrong password, 1 if unreachable
status() {
    local code
    code="$(curl -sS --max-time 4 -H @"$headers" -o "$resp" -w '%{http_code}' "http://$host/status" 2>/dev/null)" || return 1
    [ "$code" != 401 ] || return 2
    [ "$code" = 200 ] || return 1
    python3 -Ic '
import json, sys
s = json.load(open(sys.argv[1])); f = s.get("fw") or {}
p = f.get("pending")
print(s.get("uptime_s", "?"), f.get("version") or "?", f.get("sha") or "?",
      "?" if p is None else int(bool(p)))' "$resp" 2>/dev/null
}

rc=0
cur="$(status)" || rc=$?
[ "$rc" != 2 ] || die "Неправильний пароль адміністратора (AA_ADMIN_PASS або введений)"
[ "$rc" = 0 ] || die "http://$host/ не відповідає. Плата увімкнена й у тій самій мережі?"
read -r _ cur_ver cur_sha _ <<<"$cur"
[ "$cur_sha" != "?" ] || die "На платі стара прошивка без OTA: прошийте її один раз по USB (idf.py flash)"

# The board reports only the first 8 hex digits of the hash
same_build() { [ -n "$1" ] && [ "$1" != "?" ] && [ "${new_sha:0:${#1}}" = "$1" ]; }

if same_build "$cur_sha"; then
    green "На платі вже ця сама прошивка ($cur_ver), оновлювати нічого"
    exit 0
fi
echo "Плата: http://$host/  ·  $cur_ver → $new_ver ($(du -k "$BIN" | cut -f1) КБ)"

# ---- 4. Upload ----
# No "Expect: 100-continue": the board's HTTP server does not answer it
code="$(curl --progress-bar -H @"$headers" -H 'Content-Type: application/octet-stream' -H 'Expect:' \
    --data-binary @"$BIN" -o "$resp" -w '%{http_code}' "http://$host/ota")" ||
    die "Зв'язок з платою перервався під час завантаження"
if [ "$code" != 200 ]; then
    die "Плата відмовила ($code): $(cat "$resp")"
fi
green "Прошивку записано, плата перезавантажується…"

# ---- 5. Wait for the new firmware, then for its confirmation ----
# A new firmware is confirmed once it reaches the MQTT broker. Until then any
# restart (including the automatic rollback) returns to the previous firmware.
start=$(date +%s)
booted=0
last_up=0
while :; do
    sleep 2
    elapsed=$(( $(date +%s) - start ))
    if now="$(status)"; then
        read -r up ver sha pending <<<"$now"
        if [ "$booted" = 0 ]; then
            if [ "$up" != "?" ] && [ "$up" -le $((elapsed + 5)) ]; then
                printf '\r\033[K'
                same_build "$sha" || die "Нова прошивка не запустилась, плата повернулась до попередньої ($ver)"
                green "Готово: плата працює на $ver"
                [ "$pending" = 1 ] || exit 0 # confirmed already, or firmware without "pending"
                echo "Чекаю підтвердження (брокер MQTT)…"
                booted=1
                last_up=$up
            fi
        else
            if { [ "$up" != "?" ] && [ "$up" -lt "$last_up" ]; } || ! same_build "$sha"; then
                printf '\r\033[K'
                die "Нова прошивка не підтвердилась, плата повернулась до попередньої ($ver)"
            fi
            if [ "$pending" != 1 ]; then
                printf '\r\033[K'
                green "Підтверджено: плата працює на $ver"
                exit 0
            fi
            [ "$up" = "?" ] || last_up=$up
        fi
    fi
    if [ "$elapsed" -ge "$WAIT_S" ]; then
        printf '\r\033[K'
        if [ "$booted" = 1 ]; then
            die "Прошивка не підтвердилась за ${WAIT_S} с. Без MQTT-брокера плата сама повернеться до попередньої"
        fi
        die "Плата не відповідає ${WAIT_S} с. Якщо нова прошивка не підключиться до MQTT-брокера, за 5 хв вона сама відкотиться"
    fi
    if [ "$booted" = 1 ]; then
        printf '\rОчікування підтвердження… %d с' "$elapsed"
    else
        printf '\rОчікування… %d с' "$elapsed"
    fi
done
