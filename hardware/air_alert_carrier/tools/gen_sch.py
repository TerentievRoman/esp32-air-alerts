"""Генерує air_alert_carrier.kicad_sch і .kicad_pro з design.py. Без GUI."""
import json
import os
import shutil
import subprocess
import uuid

from tools import design
from tools.kicad_format import GENERATOR, GENERATOR_VERSION, SCH_VERSION
from tools.sexp import Str, dump
from tools.symbols import build_symbols, lib_symbol

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = 'air_alert_carrier'
SCH_PATH = os.path.join(HERE, PROJECT + '.kicad_sch')
PRO_PATH = os.path.join(HERE, PROJECT + '.kicad_pro')
SYMLIB_PATH = os.path.join(HERE, 'carrier.kicad_sym')
SYMTABLE_PATH = os.path.join(HERE, 'sym-lib-table')
NS = uuid.UUID('6f1c2a7e-8d4b-4c7a-9e3f-2b5a1d0c9e88')
STUB = 5.08
TITLE = 'air_alert carrier'
REV = 'v1'
DATE = '2026-11-23'

# Напрямок «назовні» від піна у координатах аркуша (Y вниз) і кут мітки на кінці проводу.
_OUT = {0: ((-1, 0), 180), 180: ((1, 0), 0), 270: ((0, -1), 90), 90: ((0, 1), 270)}


def uid(key: str) -> Str:
    return Str(str(uuid.uuid5(NS, key)))


def _prop(name, value, x, y, hide=False, justify=None):
    eff = ['effects', ['font', ['size', 1.27, 1.27]]]
    if justify:
        eff.append(['justify', justify])
    if hide:
        eff.append(['hide', 'yes'])
    return ['property', Str(name), Str(value), ['at', round(x, 4), round(y, 4), 0], eff]


def pin_sheet_pos(part, sym, pin):
    """Точка підключення піна на аркуші (символ без повороту, Y аркуша вниз)."""
    sx, sy = part.sch_at
    return sx + pin.x, sy - pin.y


def symbol_instance(part, sym, root_uuid):
    sx, sy = part.sch_at
    node = ['symbol', ['lib_id', Str(sym.sym_id)], ['at', sx, sy, 0], ['unit', 1],
            ['exclude_from_sim', 'no'], ['in_bom', 'yes' if sym.in_bom else 'no'], ['on_board', 'yes'],
            ['dnp', 'no'], ['uuid', uid('sym:' + part.ref)],
            _prop('Reference', part.ref, sx, sy - sym.half_h - 1.27),
            _prop('Value', part.value, sx, sy + sym.half_h + 1.27),
            _prop('Footprint', part.footprint, sx, sy, hide=True),
            _prop('Datasheet', '', sx, sy, hide=True),
            _prop('Description', '', sx, sy, hide=True)]
    for p in sym.pins:
        node.append(['pin', Str(p.number), ['uuid', uid(f'pin:{part.ref}:{p.number}')]])
    node.append(['instances', ['project', Str(PROJECT),
                               ['path', Str('/' + root_uuid), ['reference', Str(part.ref)], ['unit', 1]]]])
    return node


def wiring(part, sym):
    """Провід-заглушка і глобальна мітка (або no_connect) для кожного піна."""
    out = []
    for p in sym.pins:
        x, y = pin_sheet_pos(part, sym, p)
        net = design.pin_net(part.ref, p.number)
        if net is None:
            out.append(['no_connect', ['at', round(x, 4), round(y, 4)], ['uuid', uid(f'nc:{part.ref}:{p.number}')]])
            continue
        (dx, dy), angle = _OUT[p.angle]
        ex, ey = x + dx * STUB, y + dy * STUB
        out.append(['wire', ['pts', ['xy', round(x, 4), round(y, 4)], ['xy', round(ex, 4), round(ey, 4)]],
                    ['stroke', ['width', 0], ['type', 'default']], ['uuid', uid(f'wire:{part.ref}:{p.number}')]])
        justify = 'right' if angle in (180, 270) else 'left'
        out.append(['global_label', Str(net), ['shape', 'input'], ['at', round(ex, 4), round(ey, 4), angle],
                    ['fields_autoplaced', 'yes'], ['effects', ['font', ['size', 1.27, 1.27]], ['justify', justify]],
                    ['uuid', uid(f'lbl:{part.ref}:{p.number}')],
                    _prop('Intersheetrefs', '${INTERSHEET_REFS}', ex, ey, hide=True)])
    return out


def build_schematic():
    symbols = build_symbols(design.SUPERMINI_PINS, design.DFPLAYER_PINS)
    root_uuid = str(uuid.uuid5(NS, 'root'))
    used = sorted({p.symbol for p in design.PARTS})
    sch = ['kicad_sch', ['version', SCH_VERSION], ['generator', Str(GENERATOR)],
           ['generator_version', Str(GENERATOR_VERSION)], ['uuid', Str(root_uuid)], ['paper', Str('A4')],
           ['title_block', ['title', Str(TITLE)], ['date', Str(DATE)], ['rev', Str(REV)]],
           ['lib_symbols'] + [lib_symbol(symbols[s]) for s in used]]
    for part in design.PARTS:
        sym = symbols[part.symbol]
        sch.extend(wiring(part, sym))
    for part in design.PARTS:
        sch.append(symbol_instance(part, symbols[part.symbol], root_uuid))
    sch.append(['sheet_instances', ['path', Str('/'), ['page', Str('1')]]])
    return sch


def _netclass(name, track, priority):
    return {'bus_width': 12, 'clearance': 0.2, 'diff_pair_gap': 0.25, 'diff_pair_via_gap': 0.25,
            'diff_pair_width': 0.2, 'line_style': 0, 'microvia_diameter': 0.3, 'microvia_drill': 0.1,
            'name': name, 'pcb_color': 'rgba(0, 0, 0, 0.000)', 'priority': priority,
            'schematic_color': 'rgba(0, 0, 0, 0.000)', 'track_width': track, 'tuning_profile': '',
            'via_diameter': 0.6, 'via_drill': 0.3, 'wire_width': 6}


def _deep_merge(dst: dict, src: dict):
    """Глибоке злиття: ключі з src перекривають dst, але сусідні ключі dst (дописані pcbnew) лишаються."""
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _deep_merge(dst[k], v)
        else:
            dst[k] = v


def project_json():
    rules = {'min_clearance': 0.2, 'min_connection': 0.0, 'min_copper_edge_clearance': 0.3,
             'min_hole_clearance': 0.25, 'min_hole_to_hole': 0.5, 'min_microvia_diameter': 0.2,
             'min_microvia_drill': 0.1, 'min_resolved_spokes': 2, 'min_silk_clearance': 0.15,
             'min_text_height': 0.8, 'min_text_thickness': 0.15, 'min_through_hole_diameter': 0.3,
             'min_track_width': 0.2, 'min_via_annular_width': 0.15, 'min_via_diameter': 0.6,
             'solder_mask_to_copper_clearance': 0.0, 'use_height_for_length_calcs': True}
    return {
        'board': {'design_settings': {'rules': rules, 'track_widths': [0.0, 0.25, 0.5],
                                      'via_dimensions': [{'diameter': 0.0, 'drill': 0.0},
                                                         {'diameter': 0.6, 'drill': 0.3}]},
                  'layer_presets': [], 'viewports': []},
        'meta': {'filename': PROJECT + '.kicad_pro', 'version': 3},
        'net_settings': {'classes': [_netclass('Default', 0.25, 2147483647), _netclass('Power', 0.5, 0)],
                         'meta': {'version': 5}, 'netclass_assignments': {},
                         'netclass_patterns': [{'netclass': 'Power', 'pattern': '+5V'},
                                               {'netclass': 'Power', 'pattern': 'GND'}]},
        'pcbnew': {'page_layout_descr_file': ''},
        'schematic': {'legacy_lib_dir': '', 'legacy_lib_list': []},
        'sheets': [[str(uuid.uuid5(NS, 'root')), 'Root']],
        'text_variables': {},
    }


def build_symbol_lib():
    symbols = build_symbols(design.SUPERMINI_PINS, design.DFPLAYER_PINS)
    lib = ['kicad_symbol_lib', ['version', SCH_VERSION], ['generator', Str(GENERATOR)],
           ['generator_version', Str(GENERATOR_VERSION)]]
    for s in symbols.values():
        node = lib_symbol(s)
        node[1] = Str(s.name)
        lib.append(node)
    return lib


KICAD_CLI = os.environ.get('KICAD_CLI', 'flatpak run --command=kicad-cli org.kicad.KiCad').split()


def upgrade_schematic():
    """Нормалізує файл до поточного формату KiCad, щоб make test і make sch давали однаковий результат."""
    if shutil.which(KICAD_CLI[0]) is None:
        return
    subprocess.run(KICAD_CLI + ['sch', 'upgrade', '--force', SCH_PATH], check=True, capture_output=True)


def main():
    with open(SCH_PATH, 'w') as f:
        f.write(dump(build_schematic()))
    upgrade_schematic()
    with open(SYMLIB_PATH, 'w') as f:
        f.write(dump(build_symbol_lib()))
    with open(SYMTABLE_PATH, 'w') as f:
        f.write(dump(['sym_lib_table', ['version', 7],
                      ['lib', ['name', Str('carrier')], ['type', Str('KiCad')],
                       ['uri', Str('${KIPRJMOD}/carrier.kicad_sym')], ['options', Str('')], ['descr', Str('')]]]))
    # pcbnew дописує свої ключі в .kicad_pro при збереженні плати: зберігаємо їх, оновлюємо лише свої.
    pro = {}
    if os.path.exists(PRO_PATH):
        with open(PRO_PATH) as f:
            pro = json.load(f)
    _deep_merge(pro, project_json())
    with open(PRO_PATH, 'w') as f:
        json.dump(pro, f, indent=2)
        f.write('\n')


if __name__ == '__main__':
    main()
