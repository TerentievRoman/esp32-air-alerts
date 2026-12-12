"""Власні схемні символи (lib_symbols) для плат v2. Координати в мм, Y вгору, крок 2.54."""
from dataclasses import dataclass

from tools.sexp import Str

PIN_LEN = 2.54
FONT = ['effects', ['font', ['size', 1.27, 1.27]]]


@dataclass
class Pin:
    number: str
    name: str
    x: float
    y: float
    angle: int        # 0: пін зліва (дивиться вправо в тіло), 180: справа, 90: знизу, 270: зверху
    etype: str = 'passive'


@dataclass
class SymbolDef:
    sym_id: str       # 'aa:Name'
    ref_prefix: str
    pins: list
    half_w: float
    half_h: float
    in_bom: bool = True
    shape: str = 'rect'

    @property
    def name(self):
        return self.sym_id.split(':', 1)[1]

    def pin(self, number):
        return next(p for p in self.pins if p.number == number)


def _two_rows(names_left, names_right, etypes):
    """16-pin модуль: 1..8 зліва зверху вниз, 9..16 справа знизу вгору."""
    pins = []
    n = len(names_left)
    top = (n - 1) * 1.27
    x = 12.7
    for i, nm in enumerate(names_left):
        num = str(i + 1)
        pins.append(Pin(num, nm, -x, top - i * 2.54, 0, etypes.get(num, 'passive')))
    for i, nm in enumerate(names_right):
        num = str(n + i + 1)
        pins.append(Pin(num, nm, x, -top + i * 2.54, 180, etypes.get(num, 'passive')))
    return pins, x - PIN_LEN, top + 2.54


def _one_column(names, etype='passive'):
    n = len(names)
    top = (n - 1) * 1.27
    return [Pin(str(i + 1), nm, -7.62, top - i * 2.54, 0, etype) for i, nm in enumerate(names)], 5.08, top + 2.54


def _module(sym_id, pins, etypes):
    n = len(pins) // 2
    left = [pins[str(i)] for i in range(1, n + 1)]
    right = [pins[str(i)] for i in range(n + 1, 2 * n + 1)]
    p, hw, hh = _two_rows(left, right, etypes)
    return SymbolDef(sym_id, 'U', p, hw, hh)


def _named(sym_id, prefix, names, etypes=None, numbers=None):
    """Один стовпець пінів; numbers — номери пінів (за замовчуванням 1..n)."""
    p, hw, hh = _one_column(names)
    for pin, num in zip(p, numbers or [str(i + 1) for i in range(len(names))]):
        pin.number = num
        pin.etype = (etypes or {}).get(pin.name, 'passive')
    return SymbolDef(sym_id, prefix, p, hw, hh)


def build_symbols(board) -> dict:
    """Усі власні символи; схема бере лише ті, що використовують деталі плати."""
    from tools.boards.common import SUPERMINI_PINS, DFPLAYER_PINS, LCD_PINS
    sm_types = {'1': 'power_out', '2': 'power_out', '3': 'power_out'}
    sm_types.update({str(i): 'bidirectional' for i in range(4, 17)})
    sm = _module('aa:ESP32C3_SuperMini', SUPERMINI_PINS, sm_types)
    df_types = {'1': 'power_in', '7': 'power_in', '10': 'power_in', '2': 'input', '3': 'output',
                '4': 'output', '5': 'output', '6': 'output', '8': 'output', '16': 'output',
                '14': 'bidirectional', '15': 'bidirectional'}
    df = _module('aa:DFPlayer_Mini', DFPLAYER_PINS, df_types)

    r = SymbolDef('aa:R', 'R', [Pin('1', '~', 0, 3.81, 270), Pin('2', '~', 0, -3.81, 90)], 1.016, 2.54)
    c = SymbolDef('aa:C_pol', 'C', [Pin('1', '+', 0, 3.81, 270), Pin('2', '-', 0, -3.81, 90)], 1.27, 2.54)
    # Номери як у footprint-ах діодів KiCad: 1 = катод, 2 = анод.
    d = SymbolDef('aa:D', 'D', [Pin('2', 'A', 0, 3.81, 270), Pin('1', 'K', 0, -3.81, 90)], 1.27, 2.54)
    jack = SymbolDef('aa:AudioJack3', 'J',
                     [Pin('S', 'SLEEVE', -7.62, 2.54, 0), Pin('T', 'TIP', -7.62, 0, 0), Pin('R', 'RING', -7.62, -2.54, 0)],
                     5.08, 5.08)
    c2 = _named('aa:Conn_01x02', 'J', ['1', '2'])
    lcd_names = [LCD_PINS[str(i)] for i in range(1, 9)]
    lcd = _named('aa:LCD_ST7789', 'J', lcd_names, {'VCC': 'power_in', 'GND': 'power_in', 'SCL': 'input', 'SDA': 'input',
                                                   'RES': 'input', 'DC': 'input', 'CS': 'input', 'BL': 'input'})
    sim_names = ['NET', 'VCC', 'BOOT', 'RXD', 'TXD', 'GND', 'RING', 'DTR', 'MICP', 'MICN', 'SPKP', 'SPKN']
    sim = _named('aa:SIM800C_Core', 'U', sim_names, {'TXD': 'output', 'RXD': 'input'}, numbers=sim_names)
    buck_names = ['IN+', 'IN-', 'OUT+', 'OUT-']
    buck = _named('aa:MP1584_Module', 'U', buck_names, numbers=buck_names)
    jp = _named('aa:SolderJumper_2', 'JP', ['1', '2'])
    tp = _named('aa:TestPoint', 'TP', ['1'])
    hole = SymbolDef('aa:MountingHole', 'H', [], 1.27, 1.27, in_bom=False, shape='circle')
    return {s.sym_id: s for s in [sm, df, r, c, d, jack, c2, lcd, sim, buck, jp, tp, hole]}


def _prop(name, value, x, y, hide=False):
    eff = ['effects', ['font', ['size', 1.27, 1.27]]]
    if hide:
        eff.append(['hide', 'yes'])
    return ['property', Str(name), Str(value), ['at', x, y, 0], eff]


def lib_symbol(s: SymbolDef) -> list:
    node = ['symbol', Str(s.sym_id), ['pin_names', ['offset', 0.508]], ['exclude_from_sim', 'no'],
            ['in_bom', 'yes' if s.in_bom else 'no'], ['on_board', 'yes'],
            _prop('Reference', s.ref_prefix, 0, s.half_h + 1.27),
            _prop('Value', s.name, 0, -(s.half_h + 1.27)),
            _prop('Footprint', '', 0, 0, hide=True),
            _prop('Datasheet', '', 0, 0, hide=True),
            _prop('Description', '', 0, 0, hide=True)]
    stroke = ['stroke', ['width', 0.254], ['type', 'default']]
    if s.shape == 'circle':
        body = ['circle', ['center', 0, 0], ['radius', s.half_w], stroke, ['fill', ['type', 'none']]]
    else:
        body = ['rectangle', ['start', -s.half_w, s.half_h], ['end', s.half_w, -s.half_h], stroke,
                ['fill', ['type', 'background']]]
    node.append(['symbol', Str(f'{s.name}_0_1'), body])
    unit = ['symbol', Str(f'{s.name}_1_1')]
    for p in s.pins:
        unit.append(['pin', p.etype, 'line', ['at', p.x, p.y, p.angle], ['length', PIN_LEN],
                     ['name', Str(p.name), FONT], ['number', Str(p.number), FONT]])
    node.append(unit)
    return node
