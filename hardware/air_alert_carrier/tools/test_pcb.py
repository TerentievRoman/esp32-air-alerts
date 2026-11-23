import json
import os
import subprocess
import unittest

from tools import design, sexp

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KICAD_CLI = os.environ.get('KICAD_CLI', 'flatpak run --command=kicad-cli org.kicad.KiCad').split()
KICAD_PY = os.environ.get('KICAD_PY', 'flatpak run --command=python3 org.kicad.KiCad').split()
BUILD = os.path.join(HERE, 'build')
PCB = os.path.join(HERE, 'air_alert_carrier.kicad_pcb')


def cli(*args):
    return subprocess.run(KICAD_CLI + list(args), cwd=HERE, capture_output=True, text=True)


def run_drc():
    out = os.path.join(BUILD, 'drc.json')
    r = cli('pcb', 'drc', '--schematic-parity', '--severity-error', '--exit-code-violations',
            '--format', 'json', '-o', out, PCB)
    with open(out) as f:
        report = json.load(f)
    return r, report


class _Generated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(BUILD, exist_ok=True)
        r = subprocess.run(KICAD_PY + ['-m', 'tools.gen_pcb'], cwd=HERE, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-3000:]
        assert os.path.exists(PCB)


class PcbTest(_Generated):
    def test_pcb_loads_and_parity(self):
        r, report = run_drc()
        self.assertIn(r.returncode, (0, 5), (r.stdout, r.stderr))
        parity = [v for v in report['violations'] if 'parity' in v['type'] or 'schematic' in v['type']]
        self.assertEqual(parity, [])

    def test_pcb_svg_renders(self):
        r = cli('pcb', 'export', 'svg', '--layers', 'F.Cu,B.Cu,Edge.Cuts,F.SilkS', '-o',
                os.path.join(BUILD, 'pcb.svg'), PCB)
        self.assertEqual(r.returncode, 0, r.stderr)


class RoutingTest(_Generated):
    def test_drc_clean(self):
        r, report = run_drc()
        self.assertEqual(report['violations'], [])
        self.assertEqual(report['unconnected_items'], [])
        self.assertEqual(r.returncode, 0, (r.stdout, r.stderr))


def _walk(node):
    yield node
    for x in node:
        if isinstance(x, list):
            yield from _walk(x)


class SilkscreenTest(_Generated):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with open(PCB) as f:
            cls.tree = sexp.parse(f.read())

    def test_j3_pin_names_on_silkscreen(self):
        texts = {str(n[1]) for n in _walk(self.tree) if n and n[0] == 'gr_text'}
        for name in ['RST', 'CE', 'DC', 'DIN', 'CLK', '3V3', 'BL', 'GND']:
            self.assertIn(name, texts)

    def test_silkscreen_text_thickness_meets_jlcpcb_minimum(self):
        # JLCPCB: шовкографія не тонша за 0,15 мм, текст не нижчий за 0,8 мм.
        checked = 0
        for n in _walk(self.tree):
            if n and n[0] in ('gr_text', 'property') and any(
                    isinstance(x, list) and x[:2] == ['layer', sexp.Str('F.SilkS')] for x in n):
                eff = next(x for x in n if isinstance(x, list) and x[0] == 'effects')
                font = next(x for x in eff if isinstance(x, list) and x[0] == 'font')
                size = next(x for x in font if isinstance(x, list) and x[0] == 'size')
                thick = next((x for x in font if isinstance(x, list) and x[0] == 'thickness'), None)
                self.assertIsNotNone(thick, n[:3])
                self.assertGreaterEqual(float(thick[1]), 0.15, n[:3])
                self.assertGreaterEqual(float(size[2]), 0.8, n[:3])
                checked += 1
        self.assertGreater(checked, 30)


if __name__ == '__main__':
    unittest.main()
