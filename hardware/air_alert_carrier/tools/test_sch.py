import json
import os
import subprocess
import unittest
import xml.etree.ElementTree as ET

from tools import design, gen_sch

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KICAD_CLI = os.environ.get('KICAD_CLI', 'flatpak run --command=kicad-cli org.kicad.KiCad').split()
BUILD = os.path.join(HERE, 'build')


def cli(*args):
    return subprocess.run(KICAD_CLI + list(args), cwd=HERE, capture_output=True, text=True)


class SchematicTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(BUILD, exist_ok=True)
        gen_sch.main()

    def test_erc_clean(self):
        out = os.path.join(BUILD, 'erc.json')
        r = cli('sch', 'erc', '--severity-error', '--exit-code-violations', '--format', 'json', '-o', out, gen_sch.SCH_PATH)
        with open(out) as f:
            report = json.load(f)
        violations = [v for s in report['sheets'] for v in s['violations']]
        self.assertEqual(r.returncode, 0, (r.stdout, r.stderr, violations))
        self.assertEqual(violations, [])

    def test_netlist_matches_design(self):
        out = os.path.join(BUILD, 'net.xml')
        r = cli('sch', 'export', 'netlist', '--format', 'kicadxml', '-o', out, gen_sch.SCH_PATH)
        self.assertEqual(r.returncode, 0, r.stderr)
        root = ET.parse(out).getroot()
        nets = {}
        for net in root.find('nets'):
            nodes = {(n.get('ref'), n.get('pin')) for n in net.findall('node')}
            if len(nodes) > 1:
                nets[net.get('name')] = nodes
        expected = {name: set(pins) for name, pins in design.NETS.items()}
        self.assertEqual(nets, expected)
        refs = {c.get('ref') for c in root.find('components')}
        self.assertEqual(refs, {p.ref for p in design.PARTS})


if __name__ == '__main__':
    unittest.main()
