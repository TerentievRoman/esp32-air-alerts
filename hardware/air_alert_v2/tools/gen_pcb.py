"""Генерує air_alert_carrier.kicad_pcb через pcbnew (python усередині flatpak KiCad).

Запуск: flatpak run --command=python3 org.kicad.KiCad -m tools.gen_pcb
"""
import math
import os

import pcbnew
from pcbnew import EDA_ANGLE, DEGREES_T, FromMM, VECTOR2I

from tools import design
from tools.kicad_format import FP_LIB_DIR
from tools.stabilize import stabilize_file

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PCB_PATH = os.path.join(HERE, 'air_alert_carrier.kicad_pcb')
FP_LIB_OUT = os.path.join(HERE, 'carrier.pretty')

SIGNAL_W = 0.25
POWER_W = 0.5
VIA_D, VIA_DRILL = 0.6, 0.3
SILK_W = 0.15          # JLCPCB: шовкографія не тонша за 0,15 мм
SILK_MIN_THICK = 0.15
PIN_TEXT = 0.8
J3_SILK = {'VCC': '3V3', 'LIGHT': 'BL'}
# Позиції позначень на шовкографії там, де вони не накладаються на інший текст чи край плати.
REF_POS = {'R1': (30.5, 11.6), 'J2': (46.46, 32.4), 'J1': (30.0, 28.9), 'C1': (31.0, 8.9)}


def mm(x, y):
    return VECTOR2I(FromMM(x), FromMM(y))


def rotate(dx, dy, rot):
    a = math.radians(rot)
    return dx * math.cos(a) + dy * math.sin(a), -dx * math.sin(a) + dy * math.cos(a)


def design_rules(board):
    ds = board.GetDesignSettings()
    ds.m_MinClearance = FromMM(0.2)
    ds.m_TrackMinWidth = FromMM(0.2)
    ds.m_ViasMinSize = FromMM(VIA_D)
    ds.m_MinThroughDrill = FromMM(VIA_DRILL)
    ds.m_ViasMinAnnularWidth = FromMM(0.15)
    ds.m_CopperEdgeClearance = FromMM(0.3)
    ds.m_HoleClearance = FromMM(0.25)
    ds.m_HoleToHoleMin = FromMM(0.5)
    ds.m_MinSilkTextHeight = FromMM(PIN_TEXT)
    ds.m_MinSilkTextThickness = FromMM(SILK_MIN_THICK)
    ds.m_SilkClearance = FromMM(0.15)
    ds.SetCopperLayerCount(2)


def add_nets(board):
    codes = {}
    for name in design.NETS:
        net = pcbnew.NETINFO_ITEM(board, name)
        board.Add(net)
        codes[name] = net.GetNetCode()
    return codes


def shape(parent, layer, kind, start, end, width=SILK_W):
    s = pcbnew.PCB_SHAPE(parent)
    s.SetShape(kind)
    s.SetStart(mm(*start))
    s.SetEnd(mm(*end))
    s.SetLayer(layer)
    s.SetWidth(FromMM(width))
    parent.Add(s)
    return s


def text(parent, layer, string, at, size=1.0, angle=0.0, halign=pcbnew.GR_TEXT_H_ALIGN_CENTER):
    t = pcbnew.PCB_TEXT(parent)
    t.SetText(string)
    t.SetPosition(mm(*at))
    t.SetLayer(layer)
    t.SetTextSize(mm(size, size))
    t.SetTextThickness(FromMM(max(SILK_MIN_THICK, size * 0.15)))
    t.SetTextAngleDegrees(angle)
    t.SetHorizJustify(halign)
    parent.Add(t)
    return t


def pth_pad(fp, number, at, first=False, size=1.7, drill=1.0):
    pad = pcbnew.PAD(fp)
    pad.SetNumber(number)
    pad.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
    pad.SetShape(pcbnew.PAD_SHAPE_RECT if first else pcbnew.PAD_SHAPE_CIRCLE)
    pad.SetSize(mm(size, size))
    pad.SetDrillSize(mm(drill, drill))
    pad.SetLayerSet(pcbnew.PAD.PTHMask())
    pad.SetPosition(mm(*at))
    fp.Add(pad)
    return pad


def module_footprint(board, part, outline, marker):
    """Один footprint на модуль: 2 ряди по 8 PTH (як PinSocket), контур модуля на шовкографії."""
    lib, name = part.footprint.split(':', 1)
    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    fp.SetReference(part.ref)
    fp.SetValue(part.value)
    fp.SetLibDescription(part.value + ' on two 1x8 2.54 mm sockets')
    for sub in part.sub_footprints:
        for num, (x, y) in zip(sub.pins, design.socket_pad_positions(part, sub)):
            pth_pad(fp, num, (x, y), first=(num == '1'))
    x0, y0, x1, y1 = outline
    shape(fp, pcbnew.F_SilkS, pcbnew.SHAPE_T_RECT, (x0, y0), (x1, y1))
    shape(fp, pcbnew.F_Fab, pcbnew.SHAPE_T_RECT, (x0, y0), (x1, y1), 0.1)
    shape(fp, pcbnew.F_CrtYd, pcbnew.SHAPE_T_RECT, (x0 - 0.25, y0 - 0.25), (x1 + 0.25, y1 + 0.25), 0.05)
    (mx0, my0, mx1, my1), label, label_at = marker
    shape(fp, pcbnew.F_SilkS, pcbnew.SHAPE_T_RECT, (mx0, my0), (mx1, my1))
    text(fp, pcbnew.F_SilkS, label, label_at, size=PIN_TEXT)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    fp.Reference().SetPosition(mm(cx, cy - 2.0))
    fp.Reference().SetTextSize(mm(1.2, 1.2))
    fp.Reference().SetTextThickness(FromMM(0.18))
    fp.Reference().SetLayer(pcbnew.F_SilkS)
    fp.Value().SetPosition(mm(cx, cy + 2.0))
    fp.Value().SetTextSize(mm(1.0, 1.0))
    fp.Value().SetTextThickness(FromMM(SILK_MIN_THICK))
    fp.Value().SetLayer(pcbnew.F_SilkS)
    board.Add(fp)
    return fp


def pin_name_labels(board, part, horizontal_rows):
    """Назви пінів модуля на шовкографії ззовні контуру, по одній на pad."""
    for sub in part.sub_footprints:
        pads = design.socket_pad_positions(part, sub)
        for num, (x, y) in zip(sub.pins, pads):
            name = part.pins[num]
            if horizontal_rows:
                outside_up = sub.suffix == 'B'
                ty = y - 1.9 if outside_up else y + 1.9
                text(board, pcbnew.F_SilkS, name, (x, ty), size=PIN_TEXT, angle=90.0,
                     halign=pcbnew.GR_TEXT_H_ALIGN_LEFT if outside_up else pcbnew.GR_TEXT_H_ALIGN_RIGHT)
            else:
                outside_left = sub.suffix == 'A'
                tx = x - 3.4 if outside_left else x + 3.4
                text(board, pcbnew.F_SilkS, name, (tx, y), size=PIN_TEXT,
                     halign=pcbnew.GR_TEXT_H_ALIGN_RIGHT if outside_left else pcbnew.GR_TEXT_H_ALIGN_LEFT)


def header_pin_labels(board, part):
    """Назви контактів гнізда 1×8 (J3) над pad-ами, біля верхнього краю плати."""
    for num, (x, y) in zip(sorted(part.pins, key=int), design.footprint_pad_positions_1x08(part)):
        name = J3_SILK.get(part.pins[num], part.pins[num])
        text(board, pcbnew.F_SilkS, name, (x, y - 2.3), size=PIN_TEXT)


def library_footprint(board, part):
    lib, name = part.footprint.split(':', 1)
    fp = pcbnew.FootprintLoad(os.path.join(FP_LIB_DIR, lib + '.pretty'), name)
    assert fp is not None, part.footprint
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    fp.SetReference(part.ref)
    fp.SetValue(part.value)
    fp.SetPosition(mm(*part.at))
    fp.SetOrientation(EDA_ANGLE(part.rot, DEGREES_T))
    # Деякі бібліотечні footprint-и (джек) несуть підказку краю плати на Edge.Cuts: вона ламає контур.
    for g in list(fp.GraphicalItems()):
        if g.GetLayer() == pcbnew.Edge_Cuts:
            fp.Remove(g)
    if not part.pins:
        fp.Reference().SetVisible(False)
    if part.ref in REF_POS:
        fp.Reference().SetPosition(mm(*REF_POS[part.ref]))
    for item in (fp.Reference(), fp.Value()):
        if item.GetTextThickness() < FromMM(SILK_MIN_THICK):
            item.SetTextThickness(FromMM(SILK_MIN_THICK))
    board.Add(fp)
    return fp


def assign_pad_nets(fp, ref, codes):
    for pad in fp.Pads():
        net = design.pin_net(ref, pad.GetNumber())
        if net:
            pad.SetNetCode(codes[net])


def edge_cuts(board):
    w, h, r = design.BOARD.width, design.BOARD.height, design.BOARD.corner_radius
    shape(board, pcbnew.Edge_Cuts, pcbnew.SHAPE_T_SEGMENT, (r, 0), (w - r, 0), 0.1)
    shape(board, pcbnew.Edge_Cuts, pcbnew.SHAPE_T_SEGMENT, (w, r), (w, h - r), 0.1)
    shape(board, pcbnew.Edge_Cuts, pcbnew.SHAPE_T_SEGMENT, (w - r, h), (r, h), 0.1)
    shape(board, pcbnew.Edge_Cuts, pcbnew.SHAPE_T_SEGMENT, (0, h - r), (0, r), 0.1)
    k = r * (1 - math.sqrt(0.5))
    for start, mid, end in [((0, r), (k, k), (r, 0)), ((w - r, 0), (w - k, k), (w, r)),
                            ((w, h - r), (w - k, h - k), (w - r, h)), ((r, h), (k, h - k), (0, h - r))]:
        a = pcbnew.PCB_SHAPE(board)
        a.SetShape(pcbnew.SHAPE_T_ARC)
        a.SetArcGeometry(mm(*start), mm(*mid), mm(*end))
        a.SetLayer(pcbnew.Edge_Cuts)
        a.SetWidth(FromMM(0.1))
        board.Add(a)


def gnd_zones(board, gnd_code):
    w, h, inset = design.BOARD.width, design.BOARD.height, 0.5
    for layer, name in [(pcbnew.F_Cu, 'GND_F'), (pcbnew.B_Cu, 'GND_B')]:
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNetCode(gnd_code)
        z.SetZoneName(name)
        z.Outline().NewOutline()
        for x, y in [(inset, inset), (w - inset, inset), (w - inset, h - inset), (inset, h - inset)]:
            z.Outline().Append(FromMM(x), FromMM(y))
        z.SetMinThickness(FromMM(0.25))
        z.SetLocalClearance(FromMM(0.3))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(FromMM(0.4))
        z.SetThermalReliefSpokeWidth(FromMM(0.5))
        board.Add(z)


def tracks(board, codes):
    layers = {'F.Cu': pcbnew.F_Cu, 'B.Cu': pcbnew.B_Cu}
    for t in design.TRACKS:
        for (x0, y0), (x1, y1) in zip(t.points, t.points[1:]):
            seg = pcbnew.PCB_TRACK(board)
            seg.SetStart(mm(x0, y0))
            seg.SetEnd(mm(x1, y1))
            seg.SetWidth(FromMM(t.width))
            seg.SetLayer(layers[t.layer])
            seg.SetNetCode(codes[t.net])
            board.Add(seg)
    for v in design.VIAS:
        via = pcbnew.PCB_VIA(board)
        via.SetPosition(mm(*v.at))
        via.SetViaType(pcbnew.VIATYPE_THROUGH)
        via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        via.SetDrill(FromMM(VIA_DRILL))
        via.SetWidth(FromMM(VIA_D))
        via.SetNetCode(codes[v.net])
        board.Add(via)


def board_silk(board):
    w = design.BOARD.width
    text(board, pcbnew.F_SilkS, 'air_alert carrier v1', (w / 2 + 12, 4.5), size=1.0)
    text(board, pcbnew.B_SilkS, 'air_alert carrier v1  2026-11', (14.0, 36.5), size=1.0).SetMirrored(True)


def build():
    board = pcbnew.NewBoard(PCB_PATH)
    design_rules(board)
    codes = add_nets(board)
    x0, y0, x1, y1 = design.SUPERMINI_OUTLINE
    for part in design.PARTS:
        if part.ref == 'U1':
            fp = module_footprint(board, part, design.SUPERMINI_OUTLINE,
                                  ((x0, (y0 + y1) / 2 - 2.5, x0 + 2.0, (y0 + y1) / 2 + 2.5), 'USB', (x0 - 1.4, (y0 + y1) / 2)))
            pin_name_labels(board, part, horizontal_rows=True)
        elif part.ref == 'U2':
            dx0, dy0, dx1, dy1 = design.DFPLAYER_OUTLINE
            cx = (dx0 + dx1) / 2
            fp = module_footprint(board, part, design.DFPLAYER_OUTLINE,
                                  ((cx - 4.5, dy0, cx + 4.5, dy0 + 2.0), 'SD', (cx, dy0 + 1.0)))
            pin_name_labels(board, part, horizontal_rows=False)
        else:
            fp = library_footprint(board, part)
            if part.ref == 'J3':
                header_pin_labels(board, part)
        assign_pad_nets(fp, part.ref, codes)
    edge_cuts(board)
    board_silk(board)
    gnd_zones(board, codes['GND'])
    tracks(board, codes)
    return board


def export_module_footprints(board):
    """carrier.pretty з U1/U2, щоб проєкт відкривався в GUI без втрачених footprint-ів."""
    os.makedirs(FP_LIB_OUT, exist_ok=True)
    io = pcbnew.PCB_IO_KICAD_SEXPR()
    for fp in board.Footprints():
        if fp.GetFPID().GetLibNickname() == 'carrier':
            io.FootprintSave(FP_LIB_OUT, fp)
    with open(os.path.join(HERE, 'fp-lib-table'), 'w') as f:
        f.write('(fp_lib_table\n\t(version 7)\n\t(lib (name "carrier")(type "KiCad")(uri "${KIPRJMOD}/carrier.pretty")(options "")(descr ""))\n)\n')


def main():
    board = build()
    board.Save(PCB_PATH)
    export_module_footprints(board)
    # Заливка зон у щойно створеній платі ігнорує зазори до отворів; після перезавантаження вона коректна.
    # Перед заливкою файл стабілізуємо, щоб порядок елементів (а з ним і результат заливки) був однаковий.
    stabilize_file(PCB_PATH)
    board = pcbnew.LoadBoard(PCB_PATH)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.Save(PCB_PATH)
    stabilize_file(PCB_PATH)
    for name in os.listdir(FP_LIB_OUT):
        stabilize_file(os.path.join(FP_LIB_OUT, name))


if __name__ == '__main__':
    main()
