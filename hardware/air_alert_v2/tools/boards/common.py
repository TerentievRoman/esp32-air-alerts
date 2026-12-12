"""Спільне для плат v2: типи, піни модулів, геометрія гнізд.

Координати плати в мм, початок у верхньому лівому куті, Y вниз (як у KiCad).
Координати схеми в мм на аркуші A4 альбомному.
"""
import math
from dataclasses import dataclass, field

# Крок між рядами пінів модулів. ПЕРЕВІРИТИ штангенциркулем на реальних модулях.
SUPERMINI_ROW_PITCH = 15.24
DFPLAYER_ROW_PITCH = 15.24
PIN_PITCH = 2.54

SOCKET_1X08 = "Connector_PinSocket_2.54mm:PinSocket_1x08_P2.54mm_Vertical"
R_AXIAL = 'Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal'
TERMINAL_2 = 'TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal'
JACK = 'Connector_Audio:Jack_3.5mm_CUI_SJ1-3523N_Horizontal'


@dataclass
class SubFootprint:
    """Одне гніздо 1×N як частина модуля. pins: номери пінів модуля для pad 1..N гнізда."""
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
    footprint: str                  # 'Lib:Name'; aa:* генеруються скриптом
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
    keepouts: dict = field(default_factory=dict)   # назва -> (x0, y0, x1, y1), без міді на обох шарах


# Піни модуля: 1..8 один ряд (5V..GPIO0), 9..16 другий ряд (GPIO21..GPIO5), нумерація по колу.
SUPERMINI_PINS = {
    '1': '5V', '2': 'GND', '3': '3V3', '4': 'GPIO4', '5': 'GPIO3', '6': 'GPIO2', '7': 'GPIO1', '8': 'GPIO0',
    '9': 'GPIO21', '10': 'GPIO20', '11': 'GPIO10', '12': 'GPIO9', '13': 'GPIO8', '14': 'GPIO7', '15': 'GPIO6', '16': 'GPIO5',
}
# Піни DFPlayer Mini: 1..8 один ряд (VCC..SPK_2), 9..16 другий ряд (IO_1..BUSY), по колу.
DFPLAYER_PINS = {
    '1': 'VCC', '2': 'RX', '3': 'TX', '4': 'DAC_R', '5': 'DAC_L', '6': 'SPK_1', '7': 'GND', '8': 'SPK_2',
    '9': 'IO_1', '10': 'GND', '11': 'IO_2', '12': 'ADKEY_1', '13': 'ADKEY_2', '14': 'USB+', '15': 'USB-', '16': 'BUSY',
}
# Модуль екрана ST7789 1,47" (гребінка 1×8): порядок типового модуля, звірити з реальним.
LCD_PINS = {'1': 'GND', '2': 'VCC', '3': 'SCL', '4': 'SDA', '5': 'RES', '6': 'DC', '7': 'CS', '8': 'BL'}


def gpio_pin(name: str) -> str:
    """Номер піна SuperMini за назвою GPIO."""
    return next(k for k, v in SUPERMINI_PINS.items() if v == name)


def pads_1xN(at, rot, n):
    """Центри n pad-ів гнізда 1×n. Pad 1 в at, далі вздовж +Y, повернуто на rot (KiCad: + = проти год. стрілки)."""
    x0, y0 = at
    a = math.radians(rot)
    out = []
    for i in range(n):
        dx, dy = 0.0, i * PIN_PITCH
        rx = dx * math.cos(a) + dy * math.sin(a)
        ry = -dx * math.sin(a) + dy * math.cos(a)
        out.append((round(x0 + rx, 3), round(y0 + ry, 3)))
    return out


def socket_pad_positions(part: Part, sub: SubFootprint):
    return pads_1xN(sub.at, sub.rot, len(sub.pins))


def pin_net(nets: dict, ref: str, pin: str):
    for net, pins in nets.items():
        if (ref, pin) in pins:
            return net
    return None


def module_pad_xy(part: Part) -> dict:
    """Номер піна модуля -> центр pad-а (для модулів на гніздах)."""
    out = {}
    for sub in part.sub_footprints:
        out.update(dict(zip(sub.pins, socket_pad_positions(part, sub))))
    return out
