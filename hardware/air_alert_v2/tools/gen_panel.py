"""Панель 100×100 з плат v2 для одного замовлення: 1 GSM + 3 BASE, перемички з отворами (mouse bites).

Запуск: flatpak run --command=python3 org.kicad.KiCad -m tools.gen_panel
Плати мають бути згенеровані (make BOARD=base pcb, make BOARD=gsm pcb).
"""
import math
import os

import pcbnew
from pcbnew import EDA_ANGLE, DEGREES_T, FromMM, VECTOR2I

from tools import boards
from tools.stabilize import stabilize_file

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(HERE, 'panel')
PANEL_PATH = os.path.join(OUT_DIR, 'air_alert_panel.kicad_pcb')

GAP = 2.0               # проміжок між платами (фреза)
TAB_W = 4.0             # ширина перемички
BITE_D = 0.5            # отвори mouse bites
BITE_PITCH = 0.8
CORNER_R = 1.0

# (плата, поворот, зсув): поворот проти годинникової (KiCad) навколо (0,0), потім зсув.
LAYOUT = [
    ('gsm', 0, (0.0, 0.0)),        # x 0..60,  y 0..58
    ('base', -90, (100.0, 0.0)),   # x 62..100, y 0..48: USB вгору, SD праворуч
    ('base', 90, (62.0, 98.0)),    # x 62..100, y 50..98: USB вниз, джек праворуч
    ('base', 180, (60.0, 98.0)),   # x 12..60, y 60..98: джек і клемник угору, до GSM
]
# Перемички: ('v', x лівого краю проміжку, центр y) або ('h', y верхнього краю проміжку, центр x).
# На BASE лише там, де біля краю немає доріжок і роз'ємів: правий край (y 2..25), нижній (x 2..17),
# верхній (x 42..47); на GSM — правий край біля модема і нижній біля D1/C1.
TABS = [('v', 60.0, 9.0), ('v', 60.0, 15.0), ('v', 60.0, 53.5),
        ('h', 48.0, 78.0), ('h', 48.0, 85.0), ('h', 58.0, 46.0), ('h', 58.0, 55.0)]


def mm(x, y):
    return VECTOR2I(FromMM(x), FromMM(y))


def rect_of(name, rot, off):
    b = boards.load(name).BOARD
    w, h = b.width, b.height
    if rot == 0:
        return (off[0], off[1], off[0] + w, off[1] + h)
    if rot == 90:      # (x, y) -> (y, -x)
        return (off[0], off[1] - w, off[0] + h, off[1])
    if rot == -90:     # (x, y) -> (-y, x)
        return (off[0] - h, off[1], off[0], off[1] + w)
    if rot == 180:
        return (off[0] - w, off[1] - h, off[0], off[1])
    raise ValueError(rot)


def rects():
    return [rect_of(n, r, o) for n, r, o in LAYOUT]


def gaps_for(rect):
    """Інтервали на сторонах плати, де вона відкрита під перемичку: {'l','r','t','b'} -> [(a, b)]."""
    x0, y0, x1, y1 = rect
    out = {'l': [], 'r': [], 't': [], 'b': []}
    for kind, edge, c in TABS:
        a, b = c - TAB_W / 2, c + TAB_W / 2
        if kind == 'v':
            if abs(x1 - edge) < 1e-6 and y0 < c < y1:
                out['r'].append((a, b))
            if abs(x0 - (edge + GAP)) < 1e-6 and y0 < c < y1:
                out['l'].append((a, b))
        else:
            if abs(y1 - edge) < 1e-6 and x0 < c < x1:
                out['b'].append((a, b))
            if abs(y0 - (edge + GAP)) < 1e-6 and x0 < c < x1:
                out['t'].append((a, b))
    return out


def _segments(p, q, gaps):
    """Відрізок p..q (по одній осі) без інтервалів gaps."""
    horiz = abs(p[1] - q[1]) < 1e-9
    a0, a1 = (p[0], q[0]) if horiz else (p[1], q[1])
    lo, hi = min(a0, a1), max(a0, a1)
    cuts = sorted(gaps)
    pieces, cur = [], lo
    for g0, g1 in cuts:
        if g1 <= cur or g0 >= hi:
            continue
        if g0 > cur:
            pieces.append((cur, g0))
        cur = max(cur, g1)
    if cur < hi:
        pieces.append((cur, hi))
    if horiz:
        return [((s, p[1]), (e, p[1])) for s, e in pieces]
    return [((p[0], s), (p[0], e)) for s, e in pieces]


def line(board, a, b):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(mm(*a))
    s.SetEnd(mm(*b))
    s.SetLayer(pcbnew.Edge_Cuts)
    s.SetWidth(FromMM(0.1))
    board.Add(s)


def arc(board, start, mid, end):
    a = pcbnew.PCB_SHAPE(board)
    a.SetShape(pcbnew.SHAPE_T_ARC)
    a.SetArcGeometry(mm(*start), mm(*mid), mm(*end))
    a.SetLayer(pcbnew.Edge_Cuts)
    a.SetWidth(FromMM(0.1))
    board.Add(a)


def outline(board, rect):
    x0, y0, x1, y1 = rect
    r = CORNER_R
    g = gaps_for(rect)
    for a, b in _segments((x0 + r, y0), (x1 - r, y0), g['t']) + _segments((x0 + r, y1), (x1 - r, y1), g['b']) + \
            _segments((x0, y0 + r), (x0, y1 - r), g['l']) + _segments((x1, y0 + r), (x1, y1 - r), g['r']):
        line(board, a, b)
    k = r * (1 - math.sqrt(0.5))
    for start, mid, end in [((x0, y0 + r), (x0 + k, y0 + k), (x0 + r, y0)), ((x1 - r, y0), (x1 - k, y0 + k), (x1, y0 + r)),
                            ((x1, y1 - r), (x1 - k, y1 - k), (x1 - r, y1)), ((x0 + r, y1), (x0 + k, y1 - k), (x0, y1 - r))]:
        arc(board, start, mid, end)


def tabs(board):
    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID('aa', 'MouseBites'))
    fp.SetReference('MB1')
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    fp.SetBoardOnly(True)
    fp.SetExcludedFromBOM(True)
    fp.SetExcludedFromPosFiles(True)
    n = round(TAB_W / BITE_PITCH)
    for kind, edge, c in TABS:
        a, b = c - TAB_W / 2, c + TAB_W / 2
        if kind == 'v':
            line(board, (edge, a), (edge + GAP, a))
            line(board, (edge, b), (edge + GAP, b))
        else:
            line(board, (a, edge), (a, edge + GAP))
            line(board, (b, edge), (b, edge + GAP))
        for side in (edge, edge + GAP):
            for i in range(n):
                t = c - (n - 1) * BITE_PITCH / 2 + i * BITE_PITCH
                pad = pcbnew.PAD(fp)
                pad.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
                pad.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
                pad.SetSize(mm(BITE_D, BITE_D))
                pad.SetDrillSize(mm(BITE_D, BITE_D))
                pad.SetLayerSet(pad.UnplatedHoleMask())
                pad.SetPosition(mm(side, t) if kind == 'v' else mm(t, side))
                fp.Add(pad)
    board.Add(fp)


_SOURCES = []     # вихідні плати мають жити, поки панель не збережено


def _dup(item):
    try:
        d = item.Duplicate(False)
    except TypeError:
        d = item.Duplicate()
    return d.Cast() if hasattr(d, 'Cast') else d


def _net(panel, name, cache):
    if name not in cache:
        net = panel.FindNet(name)
        if net is None:
            net = pcbnew.NETINFO_ITEM(panel, name)
            panel.Add(net)
        cache[name] = net
    return cache[name]


def append(panel, name, rot, off, cache):
    """Копіює плату в панель: поворот навколо (0,0), зсув; контур плати не копіюється (його малює outline())."""
    src = pcbnew.LoadBoard(os.path.join(HERE, name, boards.load(name).META['project'] + '.kicad_pcb'))
    _SOURCES.append(src)
    items = list(src.Footprints()) + list(src.Tracks()) + list(src.Zones()) + list(src.Drawings())
    for item in items:
        if isinstance(item, pcbnew.PCB_SHAPE) and item.GetLayer() == pcbnew.Edge_Cuts:
            continue
        d = _dup(item)
        if isinstance(d, pcbnew.FOOTPRINT):
            for pad in d.Pads():
                if pad.GetNetname():
                    pad.SetNet(_net(panel, pad.GetNetname(), cache))
        elif hasattr(d, 'GetNetname') and d.GetNetname():
            d.SetNet(_net(panel, d.GetNetname(), cache))
        panel.Add(d)
        if rot:
            d.Rotate(VECTOR2I(0, 0), EDA_ANGLE(rot, DEGREES_T))
        d.Move(mm(*off))


def build():
    os.makedirs(OUT_DIR, exist_ok=True)
    panel = pcbnew.NewBoard(PANEL_PATH)
    from tools import gen_pcb
    gen_pcb.design_rules(panel)
    cache = {}
    for name, rot, off in LAYOUT:
        append(panel, name, rot, off, cache)
    for r in rects():
        outline(panel, r)
    tabs(panel)
    return panel


def main():
    panel = build()
    panel.Save(PANEL_PATH)
    stabilize_file(PANEL_PATH)
    panel = pcbnew.LoadBoard(PANEL_PATH)
    pcbnew.ZONE_FILLER(panel).Fill(panel.Zones())
    panel.Save(PANEL_PATH)
    stabilize_file(PANEL_PATH)


if __name__ == '__main__':
    main()
