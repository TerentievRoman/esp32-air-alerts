import os
import subprocess
import unittest

from tools import sexp

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KICAD_CLI = os.environ.get('KICAD_CLI', 'flatpak run --command=kicad-cli org.kicad.KiCad').split()
KICAD_PY = os.environ.get('KICAD_PY', 'flatpak run --command=python3 org.kicad.KiCad').split()
PANEL = os.path.join(HERE, 'panel', 'air_alert_panel.kicad_pcb')
BUILD = os.path.join(HERE, 'build', 'panel')


def _walk(node):
    yield node
    for x in node:
        if isinstance(x, list):
            yield from _walk(x)


class PanelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(KICAD_PY + ['-m', 'tools.gen_panel'], cwd=HERE, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-3000:]
        with open(PANEL) as f:
            cls.tree = sexp.parse(f.read())

    def test_fits_100x100(self):
        xs, ys = [], []
        for n in _walk(self.tree):
            if n and n[0] == 'gr_line' or (n and n[0] == 'gr_arc'):
                if any(isinstance(x, list) and x[:2] == ['layer', sexp.Str('Edge.Cuts')] for x in n):
                    for x in n:
                        if isinstance(x, list) and x[0] in ('start', 'end', 'mid'):
                            xs.append(float(x[1]))
                            ys.append(float(x[2]))
        self.assertTrue(xs)
        self.assertLessEqual(max(xs) - min(xs), 100.0 + 1e-6)
        self.assertLessEqual(max(ys) - min(ys), 100.0 + 1e-6)

    def test_board_count(self):
        refs = [str(n[2]) for n in _walk(self.tree) if n and n[0] == 'property' and str(n[1]) == 'Reference']
        self.assertEqual(refs.count('U4'), 1)     # модем лише на GSM
        self.assertEqual(refs.count('U2'), 4)     # DFPlayer на кожній платі
        self.assertGreaterEqual(refs.count('U1'), 2)

    def test_outline_is_valid(self):
        import json
        os.makedirs(BUILD, exist_ok=True)
        out = os.path.join(BUILD, 'drc.json')
        subprocess.run(KICAD_CLI + ['pcb', 'drc', '--format', 'json', '-o', out, PANEL], cwd=HERE,
                       capture_output=True, text=True)
        with open(out) as f:
            report = json.load(f)
        bad = [v['description'] for v in report['violations'] if v['type'] in ('invalid_outline', 'malformed_courtyard')]
        self.assertEqual(bad, [])

    def test_gerbers_export(self):
        os.makedirs(BUILD, exist_ok=True)
        r = subprocess.run(KICAD_CLI + ['pcb', 'export', 'gerbers', '--layers', 'F.Cu,B.Cu,Edge.Cuts', '-o', BUILD + '/',
                                        PANEL], cwd=HERE, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == '__main__':
    unittest.main()
