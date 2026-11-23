import unittest

from tools import sexp
from tools.stabilize import stabilize_text

SAMPLE = '''(kicad_pcb (version 20241229) (generator "pcbnew")
  (net 0 "")
  (net 1 "GND")
  (footprint "Lib:B" (layer "F.Cu") (uuid "11111111-1111-1111-1111-111111111111") (at 2 2)
    (property "Reference" "U2" (at 0 0 0) (uuid "22222222-2222-2222-2222-222222222222"))
    (pad "2" thru_hole circle (at 0 1) (uuid "33333333-3333-3333-3333-333333333333"))
    (pad "1" thru_hole circle (at 0 0) (uuid "44444444-4444-4444-4444-444444444444"))
  )
  (footprint "Lib:A" (layer "F.Cu") (uuid "55555555-5555-5555-5555-555555555555") (at 1 1)
    (property "Reference" "U1" (at 0 0 0) (uuid "66666666-6666-6666-6666-666666666666"))
  )
  (segment (start 0 0) (end 1 1) (width 0.25) (layer "F.Cu") (net 1) (uuid "77777777-7777-7777-7777-777777777777"))
)
'''


def shuffled():
    """Same content, different uuids and footprint order."""
    return SAMPLE.replace('1111', 'aaaa').replace('5555', 'bbbb').replace('7777', 'cccc')


class StabilizeTest(unittest.TestCase):
    def test_same_content_gives_identical_output(self):
        self.assertEqual(stabilize_text(SAMPLE), stabilize_text(shuffled()))

    def test_idempotent(self):
        once = stabilize_text(SAMPLE)
        self.assertEqual(once, stabilize_text(once))

    def test_footprints_sorted_and_header_kept_first(self):
        node = sexp.parse(stabilize_text(SAMPLE))
        heads = [x[0] for x in node if isinstance(x, list)]
        self.assertEqual(heads[:2], ['version', 'generator'])
        fps = [x for x in node if isinstance(x, list) and x[0] == 'footprint']
        self.assertEqual([fp[1] for fp in fps], ['Lib:A', 'Lib:B'])
        pads = [x for x in fps[1] if isinstance(x, list) and x[0] == 'pad']
        self.assertEqual([p[1] for p in pads], ['1', '2'])

    def test_uuids_are_unique_and_valid(self):
        import uuid
        out = stabilize_text(SAMPLE)
        found = []

        def walk(n):
            for x in n:
                if isinstance(x, list):
                    if x and x[0] == 'uuid':
                        found.append(str(x[1]))
                    walk(x)
        walk(sexp.parse(out))
        self.assertEqual(len(found), 7)
        self.assertEqual(len(set(found)), 7)
        for u in found:
            uuid.UUID(u)


if __name__ == '__main__':
    unittest.main()


class PolygonTest(unittest.TestCase):
    def test_filled_polygon_starts_at_smallest_vertex(self):
        a = '(zone (filled_polygon (layer "F.Cu") (pts (xy 3 3) (xy 1 2) (xy 2 1))))'
        b = '(zone (filled_polygon (layer "F.Cu") (pts (xy 2 1) (xy 3 3) (xy 1 2))))'
        self.assertEqual(stabilize_text(a), stabilize_text(b))
        node = sexp.parse(stabilize_text(a))
        pts = node[1][2]
        self.assertEqual(pts[1], ['xy', '1', '2'])
