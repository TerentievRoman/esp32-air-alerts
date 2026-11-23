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
         {'1': 'SPK1', '2': 'SPK2'}, at=(49.0, 39.0), rot=180.0, sch_at=(231.14, 101.6)),
    Part('J3', 'Nokia 5110', 'carrier:Conn_01x08', SOCKET_1X08,
         {'1': 'RST', '2': 'CE', '3': 'DC', '4': 'DIN', '5': 'CLK', '6': 'VCC', '7': 'LIGHT', '8': 'GND'},
         at=(10.5, 4.0), rot=90.0, sch_at=(60.96, 152.4)),
]
PARTS += [Part(f'H{i + 1}', 'M3', 'carrier:MountingHole', 'MountingHole:MountingHole_3.2mm_M3', {},
               at=xy, sch_at=(231.14 + 15.24 * i, 162.56)) for i, xy in enumerate(BOARD.holes)]

NETS = {
    '+5V': [('U1', '1'), ('U2', '1')],
    '+3V3': [('U1', '3'), ('J3', '6')],
    'GND': [('U1', '2'), ('U2', '7'), ('U2', '10'), ('J1', 'S'), ('J3', '7'), ('J3', '8')],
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

TRACKS: list = []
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
