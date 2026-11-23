# Плата-носій air_alert

Друкована плата 70×45 мм, в яку встромляються ESP32-C3 SuperMini і DFPlayer
Mini. Живлення з USB-C SuperMini, окремого входу живлення немає. 2 шари,
усі компоненти через отвори, JLCPCB.

![top](top.png)

Дизайн: `docs/superpowers/specs/2026-11-23-pcb-carrier-design.md`,
вихідні дані: `docs/hardware/pcb-brief.md`.

## ПЕРЕД ЗАМОВЛЕННЯМ

Виміряйте штангенциркулем крок між рядами пінів на реальних модулях:
у проєкті `SUPERMINI_ROW_PITCH = 15.24` і `DFPLAYER_ROW_PITCH = 15.24` мм
(`tools/design.py`). Якщо відрізняється, виправте і перезбирайте (`make all`).
Перевірте також порядок пінів SuperMini за шовкографією: клони різняться.

## Роз'єми

| Поз. | Що | Контакти |
|---|---|---|
| U1 | ESP32-C3 SuperMini, 2 гнізда 1×8 | USB-C дивиться на лівий край. Нижній ряд: 5V GND 3V3 GPIO4 GPIO3 GPIO2 GPIO1 GPIO0; верхній: GPIO5 GPIO6 GPIO7 GPIO8 GPIO9 GPIO10 GPIO20 GPIO21 |
| U2 | DFPlayer Mini, 2 гнізда 1×8 | слот SD дивиться на верхній край. Лівий стовпець: VCC RX TX DAC_R DAC_L SPK_1 GND SPK_2 |
| R1 | 1 кОм 0,25 Вт | у лінії GPIO1 → DFPlayer RX |
| C1 | 220 мкФ 10 В електролітичний, D6,3 мм, крок 2,5 мм | розв'язка +5V біля DFPlayer (імпульсний струм підсилювача і SD); «+» позначено на шовкографії |
| J1 | джек 3,5 мм стерео (CUI SJ1-3523N / PJ-3523) | TIP = DAC_L, RING = DAC_R, SLEEVE = GND; на активні колонки |
| J2 | клемник 2 конт. 5,08 мм (Phoenix MKDS 1,5/2 або аналог) | SPK_1, SPK_2; пасивний динамік 8 Ом ≤ 3 Вт |
| J3 | гніздо 1×8 для Nokia 5110 | RST(GPIO4) CE(GPIO10) DC(GPIO5) DIN(GPIO7) CLK(GPIO6) VCC(3V3) LIGHT(GND) GND |
| H1..H4 | отвори M3 | 3,5 мм від країв |

## BOM

Див. `bom.csv`. Коротко: 5 гнізд 1×8 2,54 мм (female; U1 і U2 займають по два),
резистор 1 кОм, конденсатор 220 мкФ, джек 3,5 мм THT, клемник 2×5,08 мм. Модулі окремо.

## Замовлення на JLCPCB

Завантажити `gerber.zip`. Параметри: 2 шари, 70×45 мм, товщина 1,6 мм,
HASL, колір на смак, решта за замовчуванням.

## Як перезібрати

Потрібен KiCad 10 як flatpak `org.kicad.KiCad` з бібліотеками (ставляться разом).

```bash
make all      # тести, ERC, DRC, schematic.pdf, bom.csv, gerber.zip
make render   # build/top.png, build/bottom.png
```

Усе генерується скриптами без GUI: `tools/design.py` — єдине джерело правди
(деталі, нети, розміщення, траси), `tools/gen_sch.py` пише схему,
`tools/gen_pcb.py` будує плату через pcbnew. Проєкт відкривається і в GUI
KiCad (`air_alert_carrier.kicad_pro`); правки в GUI буде перезаписано при
наступному `make gen`.
