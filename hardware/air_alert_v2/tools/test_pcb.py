import json
import os
import subprocess
import unittest

from tools import boards, sexp

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KICAD_CLI = os.environ.get('KICAD_CLI', 'flatpak run --command=kicad-cli org.kicad.KiCad').split()
KICAD_PY = os.environ.get('KICAD_PY', 'flatpak run --command=python3 org.kicad.KiCad').split()
BUILD = os.path.join(HERE, 'build')
BOARDS = os.environ.get('AA_BOARDS', 'base gsm').split()


def cli(*args):
    return subprocess.run(KICAD_CLI + list(args), cwd=HERE, capture_output=True, text=True)


def pcb_path(name):
    return os.path.join(HERE, name, boards.load(name).META['project'] + '.kicad_pcb')


def _walk(node):
    yield node
    for x in node:
        if isinstance(x, list):
            yield from _walk(x)


class _Generated(unittest.TestCase):
    reports = {}
    trees = {}

    @classmethod
    def setUpClass(cls):
        if _Generated.trees:
            return
        os.makedirs(BUILD, exist_ok=True)
        for name in BOARDS:
            r = subprocess.run(['python3', '-m', 'tools.gen_sch', name], cwd=HERE, capture_output=True, text=True)
            assert r.returncode == 0, r.stderr[-3000:]
            r = subprocess.run(KICAD_PY + ['-m', 'tools.gen_pcb', name], cwd=HERE, capture_output=True, text=True)
            assert r.returncode == 0, r.stderr[-3000:]
            out = os.path.join(BUILD, f'drc_{name}.json')
            r = cli('pcb', 'drc', '--schematic-parity', '--severity-error', '--exit-code-violations',
                    '--format', 'json', '-o', out, pcb_path(name))
            with open(out) as f:
                _Generated.reports[name] = (r, json.load(f))
            with open(pcb_path(name)) as f:
                _Generated.trees[name] = sexp.parse(f.read())

    def each(self):
        for name in BOARDS:
            with self.subTest(board=name):
                yield name, boards.load(name)

    def texts(self, name):
        return {str(n[1]) for n in _walk(self.trees[name]) if n and n[0] == 'gr_text'}


class PcbTest(_Generated):
    def test_drc_clean(self):
        for name, _ in self.each():
            r, report = self.reports[name]
            msgs = [(v['type'], v['description'], [i.get('description') for i in v.get('items', [])])
                    for v in report['violations']]
            self.assertEqual(msgs, [])
            self.assertEqual(report['unconnected_items'], [])
            self.assertEqual(report.get('schematic_parity', []), [])
            self.assertEqual(r.returncode, 0, (r.stdout, r.stderr))

    def test_pcb_svg_renders(self):
        for name, _ in self.each():
            r = cli('pcb', 'export', 'svg', '--layers', 'F.Cu,B.Cu,Edge.Cuts,F.SilkS', '-o',
                    os.path.join(BUILD, f'pcb_{name}.svg'), pcb_path(name))
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_board_silk_texts(self):
        lcd = ['GND', '3V3', 'SCL', 'SDA', 'RES', 'DC', 'CS', 'BL']
        for name, b in self.each():
            texts = self.texts(name)
            for t in [b.META['title'], 'github.com/TerentievRoman/esp32-air-alerts', 'ID: ____'] + lcd:
                self.assertIn(t, texts)
            self.assertFalse(any('KYIV' in t.upper() or 'КИЇВ' in t.upper() or 'KIEV' in t.upper() for t in texts))

    def test_wide_modem_power_tracks(self):
        for name, b in self.each():
            for t in b.TRACKS:
                if t.net in ('VMODEM', '+5V_IN'):
                    self.assertGreaterEqual(t.width, 1.0, t)

    def all_texts(self, name):
        """Тексти лише на шовкографії (gr_text, fp_text, видимі property)."""
        out = set()
        for n in _walk(self.trees[name]):
            if not n or n[0] not in ('gr_text', 'fp_text', 'property'):
                continue
            layer = next((str(x[1]) for x in n if isinstance(x, list) and x and x[0] == 'layer'), '')
            hidden = any(isinstance(x, list) and x and x[0] == 'hide' and str(x[1]) == 'yes' for x in _walk(n))
            if layer in ('F.SilkS', 'B.SilkS') and not hidden:
                out.add(str(n[1]) if n[0] == 'gr_text' else str(n[2]))
        return out

    def test_gsm_silk(self):
        # Підписи, що запобігають помилкам складання: контакти модема, IN/OUT MP1584, полярність входу 5 В.
        if 'gsm' in BOARDS:
            texts = self.all_texts('gsm')
            for t in ['4.0V!', 'ANT', '5V 2A', 'AIR ALERT v2 GSM', 'NET', 'VCC', 'BOOT', 'RXD', 'TXD',
                      'IN+', 'IN-', 'OUT+', 'OUT-', '+5V', 'K']:
                self.assertIn(t, texts)

    def test_speaker_terminal_labelled(self):
        for name, _ in self.each():
            self.assertIn('SPK', self.all_texts(name))

    def test_d1_polarity_mark_not_covered(self):
        if 'gsm' in BOARDS:
            out = os.path.join(BUILD, 'drc_gsm_all.json')
            cli('pcb', 'drc', '--format', 'json', '-o', out, pcb_path('gsm'))
            with open(out) as f:
                report = json.load(f)
            bad = [v['description'] for v in report['violations'] if v['type'] in ('silk_overlap', 'silk_over_copper')
                   and any('D1' in i.get('description', '') for i in v.get('items', []))]
            self.assertEqual(bad, [])

    def test_antenna_keepouts_exist(self):
        for name, b in self.each():
            names = {str(n[1]) for n in _walk(self.trees[name]) if n and n[0] == 'name'}
            self.assertIn('KEEPOUT_ESP_ANT', names)
            if name == 'gsm':
                self.assertIn('KEEPOUT_GSM_ANT', names)

    def test_silkscreen_text_thickness_meets_jlcpcb_minimum(self):
        # JLCPCB: шовкографія не тонша за 0,15 мм, текст не нижчий за 0,8 мм.
        for name, _ in self.each():
            checked = 0
            for n in _walk(self.trees[name]):
                if n and n[0] in ('gr_text', 'property') and any(
                        isinstance(x, list) and x[0] == 'layer' and str(x[1]) in ('F.SilkS', 'B.SilkS') for x in n):
                    eff = next(x for x in n if isinstance(x, list) and x[0] == 'effects')
                    font = next(x for x in eff if isinstance(x, list) and x[0] == 'font')
                    size = next(x for x in font if isinstance(x, list) and x[0] == 'size')
                    thick = next((x for x in font if isinstance(x, list) and x[0] == 'thickness'), None)
                    self.assertIsNotNone(thick, n[:3])
                    self.assertGreaterEqual(float(thick[1]), 0.15, n[:3])
                    self.assertGreaterEqual(float(size[2]), 0.8, n[:3])
                    checked += 1
            self.assertGreater(checked, 10)


if __name__ == '__main__':
    unittest.main()
