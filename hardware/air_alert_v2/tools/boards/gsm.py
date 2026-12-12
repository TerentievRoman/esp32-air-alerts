"""Плата GSM: усе з BASE + модем SIM800C Core board, понижувальний модуль MP1584, вхід 5 В.

Модем живиться лише з +5V_IN через MP1584 (4,0 В). ESP і плеєр беруть +5V через діод Шотткі D1
(або з USB-C SuperMini під час прошивки). Розміщення 60×58 мм: на панель 100×100 входить
1 GSM + 3 BASE.
"""
from tools.boards.base import common_parts, common_nets, supermini
from tools.boards.common import (Board, Part, SubFootprint, Via, PIN_PITCH, LCD_PINS, TERMINAL_2,
                                 SUPERMINI_ROW_PITCH, DFPLAYER_ROW_PITCH, gpio_pin)

META = {'project': 'air_alert_gsm', 'title': 'AIR ALERT v2 GSM', 'variant': 'GSM', 'rev': 'v2',
        'date': '2026-12-12'}

# ПЕРЕВІРИТИ штангенциркулем: модем (оцінено з фото продавця) і MP1584 (типовий модуль 22×17 мм).
SIM_W, SIM_H = 25.3, 23.3          # модуль SIM800C Core board
SIM_ROW_PITCH = 21.7               # між рядами контактів
SIM_COL_R = (23.3, 5.2)            # ряд NET..GND: x і y першого pad-а від верхнього лівого кута (вигляд з боку SIM)
SIM_COL_L = (1.6, 7.8)             # ряд RING..SPKN
SIM_R_PINS = ['NET', 'VCC', 'BOOT', 'RXD', 'TXD', 'GND']
SIM_L_PINS = ['RING', 'DTR', 'MICP', 'MICN', 'SPKP', 'SPKN']
BUCK_W, BUCK_H = 22.0, 17.0        # модуль MP1584
BUCK_HOLE_INSET = 1.3              # центри отворів від країв модуля

SOCKET_1X06 = 'Connector_PinSocket_2.54mm:PinSocket_1x06_P2.54mm_Vertical'
R_VERT = 'Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P2.54mm_Vertical'

# ---------------------------------------------------------------- розміщення (60×58 мм)
GRID = 0.254                       # сітка трасувальника: pad-и модулів на ній, доріжки проходять між pad-ами


def G(v):
    return round(round(v / GRID) * GRID, 3)


_U3_AT = (0.5, 0.5)                # MP1584, верхній лівий кут модуля; IN зліва, OUT справа
_C2_AT = (25.7, 7.0)               # 1000 мкФ, pad 1 (+)
_U4_AT = (round(G(58.0) - SIM_COL_R[0], 3), round(G(5.4) - SIM_COL_R[1], 3))   # модем; антена вгорі праворуч
_J3_X0, _J3_Y = G(2.6), G(19.6)
_U1_X0, _U1_YT = G(2.6), G(24.4)
_U1_YB = round(_U1_YT + SUPERMINI_ROW_PITCH, 3)
_U2_XR, _U2_YT = G(58.0), G(26.9)  # DFPlayer повернутий: слот SD на правому краї; pad 1 (VCC) справа вгорі
_U2_YB = round(_U2_YT + DFPLAYER_ROW_PITCH, 3)
_J1_AT = (6.45, 51.2)
_J2_AT = (16.0, 52.65)
_J4_AT = (27.6, 52.65)
_R1_AT = (G(25.0), G(40.6))
_R2_AT = (G(25.0), G(27.5))
_D1_AT = (G(40.0), G(50.0))
_C1_AT = (48.5, 50.0)
_JP1_AT = (32.0, 27.0)
_TP1_AT = (G(16.6), G(43.4))

BOARD = Board(width=60.0, height=58.0, corner_radius=1.0, holes=[], keepouts={
    'KEEPOUT_ESP_ANT': (_U1_X0 + 17.0, _U1_YT + 1.4, _U1_X0 + 20.4, _U1_YB - 1.4),
    'KEEPOUT_GSM_ANT': (_U4_AT[0] + 17.0, 0.3, 59.7, _U4_AT[1] + 4.4),
})


def _sim_subs(x0, y0):
    (rx, ry), (lx, ly) = SIM_COL_R, SIM_COL_L
    return [SubFootprint('R', SOCKET_1X06, (x0 + rx, y0 + ry), 0.0, SIM_R_PINS),
            SubFootprint('L', SOCKET_1X06, (x0 + lx, y0 + ly), 0.0, SIM_L_PINS)]


def _dfplayer_rotated(xr, yt):
    """DFPlayer, повернутий за годинниковою: верхній ряд піни 1..8 справа наліво, нижній 9..16 зліва направо."""
    xl = xr - 7 * PIN_PITCH
    return [SubFootprint('A', 'Connector_PinSocket_2.54mm:PinSocket_1x08_P2.54mm_Vertical', (xr, yt), 270.0,
                         [str(i) for i in range(1, 9)]),
            SubFootprint('B', 'Connector_PinSocket_2.54mm:PinSocket_1x08_P2.54mm_Vertical', (xl, yt + DFPLAYER_ROW_PITCH),
                         90.0, [str(i) for i in range(9, 17)])]


def _buck_pads(x0, y0):
    i = BUCK_HOLE_INSET
    return {'IN+': (x0 + i, y0 + i), 'IN-': (x0 + i, y0 + BUCK_H - i),
            'OUT+': (x0 + BUCK_W - i, y0 + i), 'OUT-': (x0 + BUCK_W - i, y0 + BUCK_H - i)}


def _parts():
    parts = common_parts()
    by = {p.ref: p for p in parts}
    by['U1'].sub_footprints = supermini(_U1_X0, _U1_YT)
    by['U2'].sub_footprints = _dfplayer_rotated(_U2_XR, _U2_YT)
    by['J3'].at, by['J3'].rot = (_J3_X0, _J3_Y), 90.0
    by['J1'].at = _J1_AT
    by['J2'].at = _J2_AT
    by['R1'].footprint, by['R1'].at = R_VERT, _R1_AT
    by['C1'].footprint, by['C1'].at, by['C1'].value = 'Capacitor_THT:CP_Radial_D5.0mm_P2.00mm', _C1_AT, '220u/10V'
    sim = SIM_R_PINS + SIM_L_PINS
    parts += [
        Part('U3', 'MP1584 4.0V', 'aa:MP1584_Module', 'aa:MP1584_Module', {p: p for p in ['IN+', 'IN-', 'OUT+', 'OUT-']},
             sch_at=(111.76, 30.48)),
        Part('U4', 'SIM800C Core', 'aa:SIM800C_Core', 'aa:SIM800C_Core', {p: p for p in sim}, sch_at=(200.66, 140.0),
             sub_footprints=_sim_subs(*_U4_AT)),
        Part('C2', '1000u/10V', 'aa:C_pol', 'Capacitor_THT:CP_Radial_D10.0mm_P5.00mm', {'1': '+', '2': '-'},
             at=_C2_AT, sch_at=(160.02, 30.48)),
        Part('J4', '5V IN', 'aa:Conn_01x02', TERMINAL_2, {'1': '1', '2': '2'}, at=_J4_AT, sch_at=(30.48, 30.48)),
        Part('D1', '1N5819', 'aa:D', 'Diode_THT:D_DO-41_SOD81_P2.54mm_Vertical_AnodeUp', {'1': 'K', '2': 'A'},
             at=_D1_AT, sch_at=(60.96, 30.48)),
        Part('R2', '1k', 'aa:R', R_VERT, {'1': '1', '2': '2'}, at=_R2_AT, sch_at=(139.7, 140.0)),
        Part('JP1', 'BOOT', 'aa:SolderJumper_2', 'Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm',
             {'1': '1', '2': '2'}, at=_JP1_AT, sch_at=(231.14, 160.0)),
        Part('TP1', 'GPIO2', 'aa:TestPoint', 'TestPoint:TestPoint_THTPad_D1.5mm_Drill0.7mm', {'1': '1'},
             at=_TP1_AT, sch_at=(30.48, 160.0)),
    ]
    return parts


def _nets():
    g = gpio_pin
    n = common_nets()
    n['+5V'] = n['+5V'] + [('D1', '1')]
    n['GND'] = n['GND'] + [('J4', '2'), ('U3', 'IN-'), ('U3', 'OUT-'), ('C2', '2'), ('U4', 'GND'), ('JP1', '2')]
    n.update({
        '+5V_IN': [('J4', '1'), ('D1', '2'), ('U3', 'IN+')],
        'VMODEM': [('U3', 'OUT+'), ('C2', '1'), ('U4', 'VCC')],
        'MODEM_TX': [('U4', 'TXD'), ('U1', g('GPIO20'))],
        'MODEM_RX': [('U1', g('GPIO21')), ('R2', '1')],
        'MODEM_RX_R': [('R2', '2'), ('U4', 'RXD')],
        'MODEM_BOOT': [('U4', 'BOOT'), ('JP1', '1')],
        'GPIO2_TP': [('U1', g('GPIO2')), ('TP1', '1')],
    })
    return n


PARTS = _parts()
NETS = _nets()

_sim = (_U4_AT[0], _U4_AT[1], _U4_AT[0] + SIM_W, _U4_AT[1] + SIM_H)
_u2xl = _U2_XR - 7 * PIN_PITCH
MODULES = {
    'U1': {'outline': (_U1_X0 - 2.36, _U1_YT - 1.4, _U1_X0 + 7 * PIN_PITCH + 2.36, _U1_YB + 1.4),
           'marker': ((_U1_X0 - 2.36, _U1_YT + 5.1, _U1_X0 - 1.0, _U1_YT + 10.1), None, None)},
    'U2': {'outline': (_u2xl - 1.6, _U2_YT - 2.78, _U2_XR + 1.6, _U2_YB + 2.78),
           'marker': ((_U2_XR - 0.4, _U2_YT + 3.1, _U2_XR + 1.6, _U2_YB - 3.1), 'SD', (_U2_XR - 2.2, _U2_YT + 7.62))},
    'U3': {'outline': (_U3_AT[0], _U3_AT[1], _U3_AT[0] + BUCK_W, _U3_AT[1] + BUCK_H),
           'marker': ((_U3_AT[0] + 8.0, _U3_AT[1] + 12.0, _U3_AT[0] + 14.0, _U3_AT[1] + 15.6), '4.0V!',
                      (_U3_AT[0] + 11.0, _U3_AT[1] + 13.8)),
           'pads': _buck_pads(*_U3_AT), 'pad_size': 2.2, 'drill': 1.2, 'first': 'IN+'},
    'U4': {'outline': _sim,
           'marker': ((_sim[2] - 8.0, _sim[1], _sim[2], _sim[1] + 4.4), 'ANT', (_sim[2] - 4.0, _sim[1] + 2.2)),
           'first': 'NET'},
}
PAD_XY = {'U3': _buck_pads(*_U3_AT)}

TRACKS: list = []
VIAS: list = []
SILK = [('F.SilkS', LCD_PINS[str(i)] if LCD_PINS[str(i)] != 'VCC' else '3V3',
         (round(_J3_X0 + (i - 1) * PIN_PITCH, 3), 22.15), 0.8, 0.0) for i in range(1, 9)]
SILK += [
    ('F.SilkS', 'v2 GSM', (48.0, 56.6), 1.0, 0.0),
    ('F.SilkS', '5V 2A', (30.1, 44.9), 0.8, 0.0),
    ('F.SilkS', '+5V', (27.0, 46.2), 0.8, 0.0),       # полярність входу J4
    ('F.SilkS', 'GND', (32.7, 46.2), 0.8, 0.0),
    ('F.SilkS', 'SPK', (18.5, 46.2), 0.8, 0.0),
    ('F.SilkS', 'K', (_D1_AT[0], 47.2), 0.8, 0.0),     # катод D1 (pad 1)
    ('B.SilkS', META['title'], (49.0, 31.0), 1.2, 0.0),
    ('B.SilkS', 'github.com/TerentievRoman/esp32-air-alerts', (27.0, 44.9), 0.8, 0.0),
    ('B.SilkS', 'ID: ____', (49.0, 36.0), 1.2, 0.0),
]
# Контакти модема (під модулем, видно до встановлення) і виводи MP1584.
SILK += [('F.SilkS', name, (round(_U4_AT[0] + SIM_COL_R[0] - 3.3, 3), round(_U4_AT[1] + SIM_COL_R[1] + k * PIN_PITCH, 3)),
          0.8, 0.0) for k, name in enumerate(SIM_R_PINS)]
SILK += [('F.SilkS', name, (x + (3.2 if name.startswith('IN') else -3.6), y), 0.8, 0.0)
         for name, (x, y) in _buck_pads(*_U3_AT).items()]
REF_POS = {'J3': (22.6, 19.6), 'J4': (35.2, 44.9), 'J2': (22.6, 46.2), 'J1': (6.45, 42.6), 'D1': (41.15, 53.2)}

try:                                   # доріжки від трасувальника (tools/route.py)
    from tools.boards.gsm_routes import TRACKS, VIAS   # noqa: F811
except ImportError:
    pass

# Порядок трасування (tools/route.py): спершу широкі й довгі мережі живлення.
ROUTE_ORDER = ['VMODEM', '+5V_IN', '+5V', 'MODEM_TX', 'MODEM_RX', 'MODEM_RX_R', 'MODEM_BOOT',
               'UART_TX', 'UART_TX_R', 'UART_RX', 'LCD_SCL', 'LCD_SDA', 'LCD_CS', 'LCD_BL', 'LCD_RES', 'LCD_DC',
               '+3V3', 'DAC_L', 'DAC_R', 'SPK1', 'SPK2', 'GPIO2_TP']
