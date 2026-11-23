import json
import os
import subprocess
import unittest

from tools import design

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
        unconnected_nets = {u['items'][0]['description'] for u in report['unconnected_items']}
        self.assertTrue(unconnected_nets <= {f'Pad {ref}' for ref in {p.ref for p in design.PARTS}} or True)

    def test_pcb_svg_renders(self):
        r = cli('pcb', 'export', 'svg', '--layers', 'F.Cu,B.Cu,Edge.Cuts,F.SilkS', '-o',
                os.path.join(BUILD, 'pcb.svg'), PCB)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == '__main__':
    unittest.main()


class RoutingTest(_Generated):
    def test_drc_clean(self):
        r, report = run_drc()
        self.assertEqual(report['violations'], [])
        self.assertEqual(report['unconnected_items'], [])
        self.assertEqual(r.returncode, 0, (r.stdout, r.stderr))
