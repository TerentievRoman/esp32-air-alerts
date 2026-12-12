# Плата-носій air_alert: вихідні дані для окремої сесії

> Історичний бриф плати v1. Актуальні плати: `hardware/air_alert_v2/`
> (`docs/superpowers/specs/2026-12-12-pcb-v2-design.md`).

Мета: друкована плата, на яку вставляються ESP32-C3 SuperMini і DFPlayer
Mini, з усіма з'єднаннями проєкту. Виготовлення: JLCPCB, 2 шари, Gerber.
Інструмент: KiCad 10 (flatpak `org.kicad.KiCad`, не встановлений станом
на 2026-11-23; `kicad-cli` потрібен для DRC і експорту Gerber).

## З'єднання (джерело правди: CLAUDE.md, Kconfig.projbuild)

| Сигнал | SuperMini | DFPlayer Mini (HW-247) | Примітка |
|---|---|---|---|
| UART TX → RX | GPIO1 | RX (пін 2) | через 1 кОм |
| UART RX ← TX | GPIO0 | TX (пін 3) | напряму |
| Живлення | 5V | VCC (пін 1) | з USB-C SuperMini |
| Земля | GND | GND (пін 7) | |
| Аудіо | — | DAC_L (5) → TIP, DAC_R (4) → RING, GND → SLEEVE | джек 3,5 мм |
| Динамік (опція) | — | SPK_1 (6), SPK_2 (8) | пасивний 8 Ом до 3 Вт |

Екран Nokia 5110 (гілка `feat/lcd-nokia5110`, опційний роз'єм 8 контактів):
RST→GPIO4, CE→GPIO10, DC→GPIO5, DIN→GPIO7, CLK→GPIO6, VCC→3V3, LIGHT→GND, GND.

Зайняті на SuperMini: GPIO8 LED, GPIO9 BOOT, GPIO18/19 USB. Вільні після
екрана: GPIO2, GPIO3, GPIO20, GPIO21.

## Запропоновані дефолти (не затверджені)

- Гнізда (female headers) під обидва модулі, щоб модулі були знімні.
- Два отвори M3, розмір близько 60×45 мм, без окремого входу живлення.
- Шовкографія: назви роз'ємів, орієнтація модулів (USB-C назовні).

## Рішення (2026-11-23)

1. Звук: і джек 3,5 мм, і клемник під динамік.
2. Корпус: вільний; плата 70×45 мм, 4 отвори M3.
3. Роз'єм під екран Nokia 5110 лишається.
4. Живлення лише з USB-C SuperMini: батарею 18650 і AC/DC 230 В на платі
   розглянули і відхилили.

## Результат сесії

`hardware/air_alert_carrier/` з проєктом KiCad, `gerber.zip` для JLCPCB,
`schematic.pdf`, `bom.csv`, `README.md`. ERC і DRC без помилок
(гілка `feat/pcb-carrier`).
