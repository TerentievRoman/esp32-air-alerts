"""Єдине джерело правди для плати-носія air_alert: деталі, піни, нети, розміщення, траси.

Координати плати в мм, початок у верхньому лівому куті, Y вниз (як у KiCad).
Координати схеми в мм на аркуші A4 альбомному.
"""
from dataclasses import dataclass, field

# Крок між рядами пінів модулів. ПЕРЕВІРИТИ штангенциркулем на реальних модулях.
SUPERMINI_ROW_PITCH = 15.24
DFPLAYER_ROW_PITCH = 15.24
PIN_PITCH = 2.54

SOCKET_1X08 = "Connector_PinSocket_2.54mm:PinSocket_1x08_P2.54mm_Vertical"


@dataclass
class SubFootprint:
    """Одне гніздо 1×8 як частина модуля. pins: номери пінів модуля для pad 1..8 гнізда."""
    suffix: str
    footprint: str
    at: tuple
    rot: float
    pins: list


@dataclass
class Part:
    ref: str
    value: str
    symbol: str
    footprint: str                  # 'Lib:Name'; carrier:* генеруються скриптом
    pins: dict                      # номер піна -> назва
    at: tuple = (0.0, 0.0)          # розміщення на платі (для простих деталей)
    rot: float = 0.0
    sch_at: tuple = (0.0, 0.0)
    sub_footprints: list = field(default_factory=list)


@dataclass
class Track:
    net: str
    layer: str
    width: float
    points: list


@dataclass
class Via:
    net: str
    at: tuple


@dataclass
class Board:
    width: float
    height: float
    corner_radius: float
    holes: list


# Піни модуля: 1..8 лівий ряд зверху вниз (USB зверху), 9..16 правий ряд знизу вгору.
SUPERMINI_PINS = {
    '1': '5V', '2': 'GND', '3': '3V3', '4': 'GPIO4', '5': 'GPIO3', '6': 'GPIO2', '7': 'GPIO1', '8': 'GPIO0',
    '9': 'GPIO21', '10': 'GPIO20', '11': 'GPIO10', '12': 'GPIO9', '13': 'GPIO8', '14': 'GPIO7', '15': 'GPIO6', '16': 'GPIO5',
}
# Піни DFPlayer Mini: 1..8 лівий ряд зверху вниз (слот SD зверху), 9..16 правий ряд знизу вгору.
DFPLAYER_PINS = {
    '1': 'VCC', '2': 'RX', '3': 'TX', '4': 'DAC_R', '5': 'DAC_L', '6': 'SPK_1', '7': 'GND', '8': 'SPK_2',
    '9': 'IO_1', '10': 'GND', '11': 'IO_2', '12': 'ADKEY_1', '13': 'ADKEY_2', '14': 'USB+', '15': 'USB-', '16': 'BUSY',
}

BOARD = Board(width=70.0, height=45.0, corner_radius=2.0,
              holes=[(3.5, 3.5), (66.5, 3.5), (3.5, 41.5), (66.5, 41.5)])

# U1: USB-C дивиться на лівий край плати. Нижній ряд зліва направо: піни 1..8 (5V..GPIO0),
# верхній ряд справа наліво: піни 9..16 (GPIO21..GPIO5).
_U1_X0, _U1_YT = 8.0, 12.5
_U1_YB = _U1_YT + SUPERMINI_ROW_PITCH
# U2: слот SD дивиться на верхній край. Лівий стовпець зверху вниз: 1..8, правий знизу вгору: 9..16.
_U2_XL, _U2_Y0 = 40.0, 10.0
_U2_XR = _U2_XL + DFPLAYER_ROW_PITCH

PARTS = [
    Part('U1', 'ESP32-C3 SuperMini', 'carrier:ESP32C3_SuperMini', 'carrier:ESP32C3_SuperMini', SUPERMINI_PINS, sch_at=(60.96, 81.28),
         sub_footprints=[
             SubFootprint('A', SOCKET_1X08, (_U1_X0, _U1_YB), 90.0, [str(i) for i in range(1, 9)]),
             SubFootprint('B', SOCKET_1X08, (_U1_X0 + 7 * PIN_PITCH, _U1_YT), 270.0, [str(i) for i in range(9, 17)]),
         ]),
    Part('U2', 'DFPlayer Mini', 'carrier:DFPlayer_Mini', 'carrier:DFPlayer_Mini', DFPLAYER_PINS, sch_at=(160.02, 81.28),
         sub_footprints=[
             SubFootprint('A', SOCKET_1X08, (_U2_XL, _U2_Y0), 0.0, [str(i) for i in range(1, 9)]),
             SubFootprint('B', SOCKET_1X08, (_U2_XR, _U2_Y0 + 7 * PIN_PITCH), 180.0, [str(i) for i in range(9, 17)]),
         ]),
    Part('R1', '1k', 'carrier:R', 'Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal',
         {'1': '1', '2': '2'}, at=(30.5, 14.0), rot=270.0, sch_at=(111.76, 71.12)),
    Part('J1', 'Audio 3.5mm', 'carrier:AudioJack3', 'Connector_Audio:Jack_3.5mm_CUI_SJ1-3523N_Horizontal',
         {'S': 'SLEEVE', 'T': 'TIP', 'R': 'RING'}, at=(33.0, 38.0), rot=0.0, sch_at=(231.14, 60.96)),
    Part('J2', 'SPK', 'carrier:Conn_01x02', 'TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal',
         {'1': 'SPK1', '2': 'SPK2'}, at=(43.92, 39.0), rot=0.0, sch_at=(231.14, 101.6)),
    # Розв'язка +5V біля DFPlayer: імпульсний струм підсилювача і SD, інакше можливі перезавантаження.
    Part('C1', '220u/10V', 'carrier:C_pol', 'Capacitor_THT:CP_Radial_D6.3mm_P2.50mm',
         {'1': '+', '2': '-'}, at=(33.5, 4.5), rot=0.0, sch_at=(139.7, 50.8)),
    Part('J3', 'Nokia 5110', 'carrier:Conn_01x08', SOCKET_1X08,
         {'1': 'RST', '2': 'CE', '3': 'DC', '4': 'DIN', '5': 'CLK', '6': 'VCC', '7': 'LIGHT', '8': 'GND'},
         at=(10.5, 4.0), rot=90.0, sch_at=(60.96, 152.4)),
]
PARTS += [Part(f'H{i + 1}', 'M3', 'carrier:MountingHole', 'MountingHole:MountingHole_3.2mm_M3', {},
               at=xy, sch_at=(231.14 + 15.24 * i, 162.56)) for i, xy in enumerate(BOARD.holes)]

NETS = {
    '+5V': [('U1', '1'), ('U2', '1'), ('C1', '1')],
    '+3V3': [('U1', '3'), ('J3', '6')],
    'GND': [('U1', '2'), ('U2', '7'), ('U2', '10'), ('J1', 'S'), ('J3', '7'), ('J3', '8'), ('C1', '2')],
    'UART_TX': [('U1', '7'), ('R1', '1')],
    'UART_TX_R': [('R1', '2'), ('U2', '2')],
    'UART_RX': [('U2', '3'), ('U1', '8')],
    'DAC_L': [('U2', '5'), ('J1', 'T')],
    'DAC_R': [('U2', '4'), ('J1', 'R')],
    'SPK1': [('U2', '6'), ('J2', '1')],
    'SPK2': [('U2', '8'), ('J2', '2')],
    'LCD_RST': [('J3', '1'), ('U1', '4')],
    'LCD_CE': [('J3', '2'), ('U1', '11')],
    'LCD_DC': [('J3', '3'), ('U1', '16')],
    'LCD_DIN': [('J3', '4'), ('U1', '14')],
    'LCD_CLK': [('J3', '5'), ('U1', '15')],
}

# Контури модулів для шовкографії (мм, відносно pad 1 рядів вище): SuperMini 22.5×18, DFPlayer 20.8×21.
SUPERMINI_OUTLINE = (_U1_X0 - 2.6, _U1_YT - 1.4, _U1_X0 + 7 * PIN_PITCH + 2.6, _U1_YB + 1.4)
DFPLAYER_OUTLINE = (_U2_XL - 2.8, _U2_Y0 - 1.6, _U2_XR + 2.8, _U2_Y0 + 7 * PIN_PITCH + 1.6)

# Координати pad-ів (мм) для трас, виведені з розміщення вище.
_U1B = {p: xy for p, xy in zip([str(i) for i in range(1, 9)], [(_U1_X0 + i * PIN_PITCH, _U1_YB) for i in range(8)])}
_U1T = {str(16 - i): (_U1_X0 + i * PIN_PITCH, _U1_YT) for i in range(8)}
_U2L = {str(i + 1): (_U2_XL, _U2_Y0 + i * PIN_PITCH) for i in range(8)}
_J3 = {str(i + 1): (10.5 + i * PIN_PITCH, 4.0) for i in range(8)}
_R1 = {'1': (30.5, 14.0), '2': (30.5, 24.16)}
_J1 = {'S': (33.0, 38.0), 'R': (28.0, 33.0), 'T': (38.0, 33.0)}
_J2 = {'1': (43.92, 39.0), '2': (49.0, 39.0)}
_C1 = {'1': (33.5, 4.5), '2': (36.0, 4.5)}
PAD_XY = {'J1': _J1, 'J2': _J2, 'R1': _R1, 'C1': _C1}

_SW, _PW = 0.25, 0.5

# Траси: THT-pad-и доступні з обох шарів, тому без перехідних отворів.
# F.Cu: LCD_DC/LCD_DIN з верхнього ряду U1 (горизонталі y=6/8), 3V3, UART, DAC_L, SPK.
# B.Cu: +5V, LCD_CLK і LCD_CE (через проміжок між рядами і між pad-ами верхнього ряду),
#       LCD_RST навколо лівого краю U1, DAC_R, SPK1.
TRACKS = [
    Track('LCD_DC', 'F.Cu', _SW, [_U1T['16'], (8.0, 6.0), (15.58, 6.0), _J3['3']]),
    Track('LCD_DIN', 'F.Cu', _SW, [_U1T['14'], (13.08, 8.0), (18.12, 8.0), _J3['4']]),
    Track('LCD_CLK', 'B.Cu', _SW, [_U1T['15'], (10.54, 17.0), (21.97, 17.0), (21.97, 9.0), (20.66, 7.5), _J3['5']]),
    Track('LCD_CE', 'B.Cu', _SW, [_U1T['11'], (20.7, 15.5), (14.35, 15.5), (14.35, 9.0), (13.04, 7.5), _J3['2']]),
    Track('LCD_RST', 'B.Cu', _SW, [_U1B['4'], (15.62, 30.0), (6.0, 30.0), (6.0, 9.0), (10.5, 9.0), _J3['1']]),
    Track('+3V3', 'F.Cu', _SW, [_U1B['3'], (13.08, 20.0), (24.51, 20.0), (24.51, 9.0), (23.2, 7.5), _J3['6']]),
    Track('+5V', 'B.Cu', _PW, [_U1B['1'], (8.0, 26.0), (32.0, 26.0), (32.0, 8.0), (40.0, 8.0), _U2L['1']]),
    Track('UART_TX', 'F.Cu', _SW, [_U1B['7'], (23.24, 25.5), (28.0, 25.5), (28.0, 14.0), _R1['1']]),
    Track('UART_TX_R', 'F.Cu', _SW, [_R1['2'], (33.5, 24.16), (33.5, 12.54), _U2L['2']]),
    Track('UART_RX', 'F.Cu', _SW, [_U2L['3'], (35.5, 15.08), (35.5, 27.74), _U1B['8']]),
    Track('DAC_L', 'F.Cu', _SW, [_U2L['5'], (37.8, 20.16), (37.8, 32.5), _J1['T']]),
    Track('DAC_R', 'B.Cu', _SW, [_U2L['4'], (37.0, 17.62), (37.0, 29.5), (28.0, 29.5), _J1['R']]),
    Track('SPK1', 'B.Cu', _PW, [_U2L['6'], (42.0, 22.7), (42.0, 33.5), (43.92, 35.5), _J2['1']]),
    Track('SPK2', 'F.Cu', _PW, [_U2L['8'], (40.0, 30.5), (49.0, 30.5), _J2['2']]),
    Track('+5V', 'B.Cu', _PW, [_C1['1'], (33.5, 8.0)]),
]
VIAS: list = []


def _pads_1x08(at, rot):
    """Центри 8 pad-ів гнізда 1×8. Pad 1 в at, далі вздовж +Y, повернуто на rot (KiCad: + = проти год. стрілки)."""
    import math
    x0, y0 = at
    a = math.radians(rot)
    out = []
    for i in range(8):
        dx, dy = 0.0, i * PIN_PITCH
        # KiCad: додатний кут обертає проти годинникової в системі з Y вниз
        rx = dx * math.cos(a) + dy * math.sin(a)
        ry = -dx * math.sin(a) + dy * math.cos(a)
        out.append((round(x0 + rx, 3), round(y0 + ry, 3)))
    return out


def socket_pad_positions(part: Part, sub: SubFootprint):
    return _pads_1x08(sub.at, sub.rot)


def footprint_pad_positions_1x08(part: Part):
    return _pads_1x08(part.at, part.rot)


def pin_net(ref: str, pin: str):
    for net, pins in NETS.items():
        if (ref, pin) in pins:
            return net
    return None
