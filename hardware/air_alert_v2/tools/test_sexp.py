import unittest

from tools import sexp
from tools.kicad_format import footprint_path


class SexpTest(unittest.TestCase):
    def test_parse_atoms_and_strings(self):
        node = sexp.parse('(pad "1" thru_hole rect (at 0 2.54 90) (net 3 "GND a\\"b"))')
        self.assertEqual(node[0], 'pad')
        self.assertEqual(node[1], sexp.Str('1'))
        self.assertIsInstance(node[1], sexp.Str)
        self.assertEqual(node[4], ['at', '0', '2.54', '90'])
        self.assertEqual(node[5][2], sexp.Str('GND a"b'))

    def test_dump_quotes_strings_and_indents(self):
        text = sexp.dump(['kicad_sch', ['version', '1'], ['prop', sexp.Str('a b'), ['at', '1', '2']]])
        self.assertEqual(text, '(kicad_sch\n\t(version 1)\n\t(prop "a b"\n\t\t(at 1 2)\n\t)\n)\n')

    def test_roundtrip_pinsocket(self):
        with open(footprint_path("Connector_PinSocket_2.54mm:PinSocket_1x08_P2.54mm_Vertical")) as f:
            text = f.read()
        node = sexp.parse(text)
        self.assertEqual(node[0], 'footprint')
        self.assertEqual(sexp.parse(sexp.dump(node)), node)


if __name__ == '__main__':
    unittest.main()
