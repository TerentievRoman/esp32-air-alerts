import math
import unittest

from tools import design
from tools.design import NETS, PARTS, BOARD


def part(ref):
    return next(p for p in PARTS if p.ref == ref)


class DesignTest(unittest.TestCase):
    def test_every_net_has_two_or_more_pins(self):
        for net, pins in NETS.items():
            self.assertGreaterEqual(len(pins), 2, net)

    def test_every_pin_in_nets_exists_on_part(self):
        seen = set()
        for net, pins in NETS.items():
            for ref, pin in pins:
                self.assertIn(pin, part(ref).pins, f"{net}: {ref}.{pin}")
                self.assertNotIn((ref, pin), seen, f"{ref}.{pin} in two nets")
                seen.add((ref, pin))

    def test_supermini_pinout_matches_brief(self):
        u1 = part('U1').pins
        self.assertEqual(u1['7'], 'GPIO1')
        self.assertEqual(u1['8'], 'GPIO0')
        self.assertEqual(u1['1'], '5V')
        self.assertEqual(u1['3'], '3V3')
        self.assertEqual(len(u1), 16)
        self.assertEqual(len(part('U2').pins), 16)

    def test_uart_tx_goes_through_r1(self):
        self.assertIn(('U1', '7'), NETS['UART_TX'])
        self.assertIn(('R1', '1'), NETS['UART_TX'])
        self.assertIn(('R1', '2'), NETS['UART_TX_R'])
        self.assertIn(('U2', '2'), NETS['UART_TX_R'])
        self.assertEqual(sorted(NETS['UART_RX']), sorted([('U2', '3'), ('U1', '8')]))

    def test_audio_jack_mapping(self):
        # SJ1-3523N pads: S = sleeve, T = tip, R = ring
        self.assertIn(('J1', 'S'), NETS['GND'])
        self.assertIn(('J1', 'T'), NETS['DAC_L'])
        self.assertIn(('J1', 'R'), NETS['DAC_R'])
        self.assertIn(('U2', '5'), NETS['DAC_L'])
        self.assertIn(('U2', '4'), NETS['DAC_R'])

    def test_speaker_terminal(self):
        self.assertIn(('U2', '6'), NETS['SPK1'])
        self.assertIn(('J2', '1'), NETS['SPK1'])
        self.assertIn(('U2', '8'), NETS['SPK2'])
        self.assertIn(('J2', '2'), NETS['SPK2'])

    def test_lcd_header(self):
        for pin, net in [('1', 'LCD_RST'), ('2', 'LCD_CE'), ('3', 'LCD_DC'), ('4', 'LCD_DIN'),
                         ('5', 'LCD_CLK'), ('6', '+3V3'), ('7', 'GND'), ('8', 'GND')]:
            self.assertIn(('J3', pin), NETS[net])
        self.assertIn(('U1', '4'), NETS['LCD_RST'])
        self.assertIn(('U1', '11'), NETS['LCD_CE'])
        self.assertIn(('U1', '16'), NETS['LCD_DC'])
        self.assertIn(('U1', '14'), NETS['LCD_DIN'])
        self.assertIn(('U1', '15'), NETS['LCD_CLK'])

    def test_power(self):
        self.assertIn(('U2', '1'), NETS['+5V'])
        self.assertIn(('U1', '1'), NETS['+5V'])
        self.assertIn(('C1', '1'), NETS['+5V'])   # розв'язка біля DFPlayer
        self.assertIn(('C1', '2'), NETS['GND'])
        for p in [('U1', '2'), ('U2', '7'), ('U2', '10')]:
            self.assertIn(p, NETS['GND'])

    def test_row_pitch_constants(self):
        self.assertEqual(design.SUPERMINI_ROW_PITCH, 15.24)
        self.assertEqual(design.DFPLAYER_ROW_PITCH, 15.24)

    def test_mounting_hole_keepout(self):
        pads = []
        for p in PARTS:
            for sub in p.sub_footprints:
                for xy in design.socket_pad_positions(p, sub):
                    pads.append(xy)
        pads += design.footprint_pad_positions_1x08(part('J3'))
        pads += list(design.PAD_XY['J1'].values()) + list(design.PAD_XY['J2'].values())
        self.assertTrue(pads)
        for hx, hy in BOARD.holes:
            for px, py in pads:
                self.assertGreaterEqual(math.hypot(px - hx, py - hy), 3.5, f"hole {hx},{hy} vs pad {px},{py}")

    def test_board_size(self):
        self.assertEqual((BOARD.width, BOARD.height), (70.0, 45.0))
        self.assertEqual(len(BOARD.holes), 4)


class PlacementTest(unittest.TestCase):
    def test_u1_rows_run_along_x(self):
        u1 = part('U1')
        a = design.socket_pad_positions(u1, u1.sub_footprints[0])  # pins 1..8, bottom row, left->right
        b = design.socket_pad_positions(u1, u1.sub_footprints[1])  # pins 9..16, top row, right->left
        self.assertLess(a[0][0], a[7][0]); self.assertEqual(a[0][1], a[7][1])
        self.assertGreater(b[0][0], b[7][0]); self.assertEqual(b[0][1], b[7][1])
        self.assertAlmostEqual(a[0][1] - b[0][1], design.SUPERMINI_ROW_PITCH)
        self.assertEqual(a[0][0], b[7][0])  # pin 1 under pin 16

    def test_u2_columns_run_along_y(self):
        u2 = part('U2')
        a = design.socket_pad_positions(u2, u2.sub_footprints[0])  # 1..8 top->bottom, left column
        b = design.socket_pad_positions(u2, u2.sub_footprints[1])  # 9..16 bottom->top, right column
        self.assertLess(a[0][1], a[7][1]); self.assertGreater(b[0][1], b[7][1])
        self.assertAlmostEqual(b[0][0] - a[0][0], design.DFPLAYER_ROW_PITCH)
        self.assertEqual(a[0][1], b[7][1])

    def test_j2_opens_toward_bottom_edge(self):
        # Footprint Phoenix MKDS: вхід для дроту на стороні +Y, тож без повороту він дивиться на нижній край.
        self.assertEqual(part('J2').rot, 0.0)
        self.assertGreater(part('J2').at[1], BOARD.height - 8.0)

    def test_j3_runs_left_to_right_along_top_edge(self):
        j3 = part('J3')
        self.assertEqual(len(j3.sub_footprints), 0)
        xs = [p[0] for p in design.footprint_pad_positions_1x08(j3)]
        self.assertEqual(xs, sorted(xs)); self.assertLess(xs[0], xs[7])


if __name__ == '__main__':
    unittest.main()
