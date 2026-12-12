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

    def test_bites_far_from_tracks(self):
        # Після розламування краї зачищають надфілем: доріжки мають бути щонайменше за 1 мм від отворів.
        import math
        holes = []
        for n in _walk(self.tree):
            if n and n[0] == 'footprint' and any(isinstance(x, list) and x[:2] == ['property', sexp.Str('Reference')]
                                                   and str(x[2]) == 'MB1' for x in n):
                fat = next(x for x in n if isinstance(x, list) and x[0] == 'at')
                for p in (x for x in n if isinstance(x, list) and x and x[0] == 'pad'):
                    at = next(x for x in p if isinstance(x, list) and x[0] == 'at')
                    holes.append((float(fat[1]) + float(at[1]), float(fat[2]) + float(at[2])))
        self.assertTrue(holes)
        worst = 99.0
        for n in self.tree:
            if isinstance(n, list) and n and n[0] == 'segment':
                st = next(x for x in n if isinstance(x, list) and x[0] == 'start')
                en = next(x for x in n if isinstance(x, list) and x[0] == 'end')
                w = float(next(x for x in n if isinstance(x, list) and x[0] == 'width')[1])
                ax, ay, bx, by = float(st[1]), float(st[2]), float(en[1]), float(en[2])
                for hx, hy in holes:
                    vx, vy = bx - ax, by - ay
                    L = vx * vx + vy * vy
                    t = 0 if L == 0 else max(0, min(1, ((hx - ax) * vx + (hy - ay) * vy) / L))
                    d = math.hypot(hx - ax - t * vx, hy - ay - t * vy) - w / 2 - 0.25
                    worst = min(worst, d)
        self.assertGreaterEqual(worst, 1.0)

    def test_gerbers_export(self):
        os.makedirs(BUILD, exist_ok=True)
        r = subprocess.run(KICAD_CLI + ['pcb', 'export', 'gerbers', '--layers', 'F.Cu,B.Cu,Edge.Cuts', '-o', BUILD + '/',
                                        PANEL], cwd=HERE, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == '__main__':
    unittest.main()
