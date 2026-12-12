"""Плата BASE: ESP32-C3 SuperMini, DFPlayer Mini, екран ST7789. Живлення з USB-C SuperMini."""
from tools.boards.common import (Board, Part, SubFootprint, Track, Via, PIN_PITCH, SOCKET_1X08, R_AXIAL,
                                 TERMINAL_2, JACK, SUPERMINI_PINS, DFPLAYER_PINS, LCD_PINS,
                                 SUPERMINI_ROW_PITCH, DFPLAYER_ROW_PITCH, gpio_pin)

META = {'project': 'air_alert_base', 'title': 'AIR ALERT v2 BASE', 'variant': 'BASE', 'rev': 'v2',
        'date': '2026-12-12'}

def common_parts():
    """Деталі, спільні для BASE і GSM (розміщення задає кожна плата окремо)."""
    return [
        Part('U1', 'ESP32-C3 SuperMini', 'aa:ESP32C3_SuperMini', 'aa:ESP32C3_SuperMini', SUPERMINI_PINS,
             sch_at=(60.96, 81.28)),
        Part('U2', 'DFPlayer Mini', 'aa:DFPlayer_Mini', 'aa:DFPlayer_Mini', DFPLAYER_PINS, sch_at=(160.02, 81.28)),
        Part('R1', '1k', 'aa:R', R_AXIAL, {'1': '1', '2': '2'}, sch_at=(111.76, 71.12)),
        Part('J1', 'Audio 3.5mm', 'aa:AudioJack3', JACK, {'S': 'SLEEVE', 'T': 'TIP', 'R': 'RING'},
             sch_at=(231.14, 60.96)),
        Part('J2', 'SPK', 'aa:Conn_01x02', TERMINAL_2, {'1': 'SPK1', '2': 'SPK2'}, sch_at=(231.14, 101.6)),
        # Розв'язка +5V біля DFPlayer: імпульсний струм підсилювача і SD.
        Part('C1', '220u/10V', 'aa:C_pol', 'Capacitor_THT:CP_Radial_D6.3mm_P2.50mm', {'1': '+', '2': '-'},
             sch_at=(139.7, 50.8)),
        Part('J3', 'ST7789 1.47"', 'aa:LCD_ST7789', SOCKET_1X08, LCD_PINS, sch_at=(60.96, 152.4)),
    ]


def common_nets():
    g = gpio_pin
    return {
        '+5V': [('U1', '1'), ('U2', '1'), ('C1', '1')],
        '+3V3': [('U1', '3'), ('J3', '2')],
        'GND': [('U1', '2'), ('U2', '7'), ('U2', '10'), ('J1', 'S'), ('J3', '1'), ('C1', '2')],
        'UART_TX': [('U1', g('GPIO1')), ('R1', '1')],
        'UART_TX_R': [('R1', '2'), ('U2', '2')],
        'UART_RX': [('U2', '3'), ('U1', g('GPIO0'))],
        'DAC_L': [('U2', '5'), ('J1', 'T')],
        'DAC_R': [('U2', '4'), ('J1', 'R')],
        'SPK1': [('U2', '6'), ('J2', '1')],
        'SPK2': [('U2', '8'), ('J2', '2')],
        'LCD_SCL': [('J3', '3'), ('U1', g('GPIO6'))],
        'LCD_SDA': [('J3', '4'), ('U1', g('GPIO7'))],
        'LCD_RES': [('J3', '5'), ('U1', g('GPIO3'))],
        'LCD_DC': [('J3', '6'), ('U1', g('GPIO4'))],
        'LCD_CS': [('J3', '7'), ('U1', g('GPIO10'))],
        'LCD_BL': [('J3', '8'), ('U1', g('GPIO5'))],
    }


# ---------------------------------------------------------------- розміщення BASE (48×38 мм)
# U1: USB-C на лівому краї; нижній ряд (y=_U1_YB) зліва направо піни 1..8 (5V..GPIO0),
# верхній ряд (y=_U1_YT) зліва направо піни 16..9 (GPIO5..GPIO21). Антена на правому кінці.
_U1_X0, _U1_YT = 2.6, 3.2
_U1_YB = _U1_YT + SUPERMINI_ROW_PITCH
# U2: слот SD на верхньому краї. Лівий стовпець зверху вниз 1..8, правий знизу вгору 9..16.
_U2_XL, _U2_Y0 = 26.1, 2.6
_U2_XR = _U2_XL + DFPLAYER_ROW_PITCH
_J3_X0, _J3_Y = 2.6, 24.0          # J3 горизонтально, pad 1 зліва
_J1_AT = (30.2, 31.2)              # джек, вхід штекера на нижній край
_J2_AT = (39.6, 32.65)             # клемник, дроти з нижнього краю
_R1_AT = (19.11, 27.4)             # R1 вертикально, pad 1 зверху
_C1_AT = (3.5, 31.0)

BOARD = Board(width=48.0, height=38.0, corner_radius=1.0, holes=[],
              keepouts={'KEEPOUT_ESP_ANT': (_U1_X0 + 17.0, _U1_YT + 1.4, _U1_X0 + 20.4, _U1_YB - 1.4)})


def supermini(x0, yt, rot=0.0):
    """Розміщення U1 як у v1: два гнізда 1×8, рядки вздовж X."""
    yb = yt + SUPERMINI_ROW_PITCH
    return [SubFootprint('A', SOCKET_1X08, (x0, yb), 90.0, [str(i) for i in range(1, 9)]),
            SubFootprint('B', SOCKET_1X08, (x0 + 7 * PIN_PITCH, yt), 270.0, [str(i) for i in range(9, 17)])]


def dfplayer(xl, y0):
    xr = xl + DFPLAYER_ROW_PITCH
    return [SubFootprint('A', SOCKET_1X08, (xl, y0), 0.0, [str(i) for i in range(1, 9)]),
            SubFootprint('B', SOCKET_1X08, (xr, y0 + 7 * PIN_PITCH), 180.0, [str(i) for i in range(9, 17)])]


def _place(parts):
    by = {p.ref: p for p in parts}
    by['U1'].sub_footprints = supermini(_U1_X0, _U1_YT)
    by['U2'].sub_footprints = dfplayer(_U2_XL, _U2_Y0)
    by['J3'].at, by['J3'].rot = (_J3_X0, _J3_Y), 90.0
    by['J1'].at = _J1_AT
    by['J2'].at = _J2_AT
    by['R1'].at, by['R1'].rot = _R1_AT, 270.0
    by['C1'].at = _C1_AT
    return parts


PARTS = _place(common_parts())
NETS = common_nets()

# Контури модулів на шовкографії і мітки (USB, SD).
MODULES = {
    # SuperMini 22,5×18 мм, DFPlayer 20,8×21 мм: поля від крайніх pad-ів до краю модуля.
    'U1': {'outline': (_U1_X0 - 2.36, _U1_YT - 1.4, _U1_X0 + 7 * PIN_PITCH + 2.36, _U1_YB + 1.4),
           'marker': ((_U1_X0 - 2.36, 8.3, _U1_X0 - 1.0, 13.3), None, None)},
    'U2': {'outline': (_U2_XL - 2.78, _U2_Y0 - 1.6, _U2_XR + 2.78, _U2_Y0 + 7 * PIN_PITCH + 1.6),
           'marker': ((_U2_XL + 3.1, _U2_Y0 - 1.6, _U2_XR - 3.1, _U2_Y0 + 0.4), 'SD', (_U2_XL + 7.62, _U2_Y0 + 2.0))},
}


def _u1(pin):
    x = _U1_X0 + (int(pin) - 1) * PIN_PITCH if int(pin) <= 8 else _U1_X0 + (16 - int(pin)) * PIN_PITCH
    return (round(x, 3), _U1_YB if int(pin) <= 8 else _U1_YT)


def _u2l(pin):
    return (_U2_XL, round(_U2_Y0 + (int(pin) - 1) * PIN_PITCH, 3))


def _j3(pin):
    return (round(_J3_X0 + (int(pin) - 1) * PIN_PITCH, 3), _J3_Y)


_J1 = {'S': _J1_AT, 'R': (_J1_AT[0] - 5, _J1_AT[1] - 5), 'T': (_J1_AT[0] + 5, _J1_AT[1] - 5)}
_J2 = {'1': _J2_AT, '2': (_J2_AT[0] + 5.08, _J2_AT[1])}
_R1 = {'1': _R1_AT, '2': (_R1_AT[0], _R1_AT[1] + 7.62)}
_C1 = {'1': _C1_AT, '2': (_C1_AT[0] + 2.5, _C1_AT[1])}
PAD_XY = {'J1': _J1, 'J2': _J2, 'R1': _R1, 'C1': _C1, 'J3': {str(i): _j3(i) for i in range(1, 9)}}

_SW, _PW = 0.25, 0.5
g = gpio_pin
TRACKS = [
    # екран: від нижнього ряду U1 вниз до J3; від верхнього ряду по B.Cu між рядами і між pad-ами
    Track('LCD_RES', 'F.Cu', _SW, [_u1(g('GPIO3')), _j3(5)]),
    Track('LCD_DC', 'B.Cu', _SW, [_u1(g('GPIO4')), (10.22, 21.0), (15.3, 21.0), _j3(6)]),
    Track('+3V3', 'F.Cu', _SW, [_u1('3'), (7.68, 20.0), (5.14, 22.54), _j3(2)]),
    Track('LCD_SCL', 'B.Cu', _SW, [_u1(g('GPIO6')), (5.14, 4.6), (6.41, 5.87), (6.41, 22.0), (7.68, 23.27), _j3(3)]),
    Track('LCD_SDA', 'B.Cu', _SW, [_u1(g('GPIO7')), (8.95, 4.47), (8.95, 22.0), (10.22, 23.27), _j3(4)]),
    Track('LCD_CS', 'B.Cu', _SW, [_u1(g('GPIO10')), (16.57, 4.47), (16.57, 22.0), (17.84, 23.27), _j3(7)]),
    Track('LCD_BL', 'F.Cu', _SW, [_u1(g('GPIO5')), (4.0, 4.6), (18.4, 4.6), (19.11, 5.31), (19.11, 21.0),
                                   (20.38, 22.27), _j3(8)]),
    # живлення: +5V по F.Cu лівим і верхнім краєм до DFPlayer, по B.Cu вниз до C1
    Track('+5V', 'F.Cu', _PW, [_u1('1'), (1.0, 16.84), (1.0, 2.0), (1.9, 1.1), (25.1, 1.1), (26.1, 2.1), _u2l(1)]),
    Track('+5V', 'B.Cu', _PW, [_u1('1'), (1.0, 20.04), (1.0, 29.5), (2.5, 31.0), _C1['1']]),
    # UART
    Track('UART_TX', 'F.Cu', _SW, [_u1(g('GPIO1')), (17.84, 21.3), (19.11, 22.57), _R1['1']]),
    Track('UART_TX_R', 'B.Cu', _SW, [_R1['2'], (21.5, 35.02), (23.3, 33.22), (23.3, 6.4), (24.56, 5.14), _u2l(2)]),
    Track('UART_RX', 'F.Cu', _SW, [_u1(g('GPIO0')), (23.6, 18.44), (23.6, 8.9), (24.82, 7.68), _u2l(3)]),
    # звук
    Track('DAC_R', 'B.Cu', _SW, [_u2l(4), (24.4, 11.82), (24.4, 24.9), (25.2, 25.7), _J1['R']]),
    Track('DAC_L', 'F.Cu', _SW, [_u2l(5), (27.6, 14.36), (27.6, 21.6), (28.4, 22.4), (34.4, 22.4), (35.2, 23.2), _J1['T']]),
    Track('SPK1', 'B.Cu', _PW, [_u2l(6), (37.9, 15.3)]),
    Track('SPK1', 'F.Cu', _PW, [(37.9, 15.3), (37.9, 30.0), (39.6, 31.7), _J2['1']]),
    Track('SPK2', 'B.Cu', _PW, [_u2l(8), (27.6, 21.98), (43.0, 21.98), (44.68, 23.66), _J2['2']]),
]
VIAS = [Via('SPK1', (37.9, 15.3))]

# Написи: J3 над pad-ами, назва й адреса на звороті.
SILK = [('F.SilkS', LCD_PINS[str(i)] if LCD_PINS[str(i)] != 'VCC' else '3V3', (_j3(i)[0], 21.55), 0.8, 0.0)
        for i in range(1, 9)]
SILK += [
    ('F.SilkS', 'v2 BASE', (13.0, 36.6), 1.0, 0.0),
    ('F.SilkS', 'SPK', (42.1, 26.2), 0.8, 0.0),
    ('B.SilkS', META['title'], (24.0, 27.0), 1.2, 0.0),
    ('B.SilkS', 'github.com/TerentievRoman/esp32-air-alerts', (24.0, 29.5), 0.8, 0.0),
    ('B.SilkS', 'ID: ____', (24.0, 32.0), 1.2, 0.0),
]
REF_POS = {'R1': (17.2, 31.2), 'C1': (4.75, 35.3), 'J1': (30.2, 36.8), 'J2': (42.1, 36.8), 'J3': (12.0, 26.4)}
