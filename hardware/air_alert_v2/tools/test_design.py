import math
import unittest

from tools import boards
from tools.boards import common

BOARDS = ['base', 'gsm']


def part(b, ref):
    return next(p for p in b.PARTS if p.ref == ref)


def all_pads(b):
    """Центри всіх pad-ів плати, відомі з опису (модулі на гніздах, гнізда 1×N, PAD_XY)."""
    pads = []
    for p in b.PARTS:
        pads += list(common.module_pad_xy(p).values())
    for ref, xy in b.PAD_XY.items():
        pads += list(xy.values())
    return pads


class _Each:
    """Запускає перевірки для кожної плати з BOARDS."""

    def boards(self):
        for name in BOARDS:
            with self.subTest(board=name):
                yield name, boards.load(name)


class CommonDesignTest(unittest.TestCase, _Each):
    def test_every_net_has_two_or_more_pins(self):
        for _, b in self.boards():
            for net, pins in b.NETS.items():
                self.assertGreaterEqual(len(pins), 2, net)

    def test_every_pin_in_nets_exists_on_part_once(self):
        for _, b in self.boards():
            seen = set()
            for net, pins in b.NETS.items():
                for ref, pin in pins:
                    self.assertIn(pin, part(b, ref).pins, f"{net}: {ref}.{pin}")
                    self.assertNotIn((ref, pin), seen, f"{ref}.{pin} in two nets")
                    seen.add((ref, pin))

    def test_uart_tx_goes_through_r1(self):
        for _, b in self.boards():
            self.assertEqual(set(b.NETS['UART_TX']), {('U1', common.gpio_pin('GPIO1')), ('R1', '1')})
            self.assertEqual(set(b.NETS['UART_TX_R']), {('R1', '2'), ('U2', '2')})
            self.assertEqual(set(b.NETS['UART_RX']), {('U2', '3'), ('U1', common.gpio_pin('GPIO0'))})

    def test_audio(self):
        for _, b in self.boards():
            self.assertIn(('J1', 'S'), b.NETS['GND'])
            self.assertEqual(set(b.NETS['DAC_L']), {('U2', '5'), ('J1', 'T')})
            self.assertEqual(set(b.NETS['DAC_R']), {('U2', '4'), ('J1', 'R')})
            self.assertEqual(set(b.NETS['SPK1']), {('U2', '6'), ('J2', '1')})
            self.assertEqual(set(b.NETS['SPK2']), {('U2', '8'), ('J2', '2')})

    def test_lcd_header_st7789(self):
        want = {'1': 'GND', '2': '+3V3', '3': 'LCD_SCL', '4': 'LCD_SDA',
                '5': 'LCD_RES', '6': 'LCD_DC', '7': 'LCD_CS', '8': 'LCD_BL'}
        gpio = {'LCD_SCL': 'GPIO6', 'LCD_SDA': 'GPIO7', 'LCD_RES': 'GPIO3',
                'LCD_DC': 'GPIO4', 'LCD_CS': 'GPIO10', 'LCD_BL': 'GPIO5'}
        for _, b in self.boards():
            for pin, net in want.items():
                self.assertIn(('J3', pin), b.NETS[net])
            for net, name in gpio.items():
                pins = [p for r, p in b.NETS[net] if r == 'U1']
                self.assertEqual([part(b, 'U1').pins[p] for p in pins], [name])

    def test_power(self):
        for _, b in self.boards():
            for p in [('U1', '1'), ('U2', '1'), ('C1', '1')]:
                self.assertIn(p, b.NETS['+5V'])
            for p in [('U1', '2'), ('U2', '7'), ('U2', '10'), ('C1', '2')]:
                self.assertIn(p, b.NETS['GND'])

    def test_row_pitch_constants(self):
        self.assertEqual(common.SUPERMINI_ROW_PITCH, 15.24)
        self.assertEqual(common.DFPLAYER_ROW_PITCH, 15.24)

    def test_mounting_hole_keepout(self):
        for _, b in self.boards():
            for hx, hy in b.BOARD.holes:
                for px, py in all_pads(b):
                    self.assertGreaterEqual(math.hypot(px - hx, py - hy), 3.5, f"hole {hx},{hy} vs pad {px},{py}")

    def test_pads_inside_board(self):
        for _, b in self.boards():
            for x, y in all_pads(b):
                self.assertTrue(1.0 <= x <= b.BOARD.width - 1.0 and 1.0 <= y <= b.BOARD.height - 1.0, (x, y))


class BaseTest(unittest.TestCase):
    def setUp(self):
        self.b = boards.load('base')

    def test_base_leaves_modem_pins_free(self):
        for name in ('GPIO2', 'GPIO20', 'GPIO21'):
            self.assertIsNone(common.pin_net(self.b.NETS, 'U1', common.gpio_pin(name)))

    def test_board_size(self):
        self.assertLessEqual(self.b.BOARD.width, 60.0)
        self.assertLessEqual(self.b.BOARD.height, 40.0)

    def test_meta(self):
        self.assertEqual(self.b.META['title'], 'AIR ALERT v2 BASE')
        self.assertEqual(self.b.META['project'], 'air_alert_base')


if __name__ == '__main__':
    unittest.main()


class GsmTest(unittest.TestCase):
    def setUp(self):
        self.b = boards.load('gsm')

    def test_modem_power_only_through_buck(self):
        n = self.b.NETS
        self.assertEqual(set(n['VMODEM']), {('U3', 'OUT+'), ('C2', '1'), ('U4', 'VCC')})
        self.assertIn(('U3', 'IN+'), n['+5V_IN'])
        self.assertIn(('J4', '1'), n['+5V_IN'])
        self.assertIn(('D1', '2'), n['+5V_IN'])      # анод (pad 2 у footprint-ах діодів KiCad)
        self.assertIn(('D1', '1'), n['+5V'])         # катод
        self.assertIn(('U1', '1'), n['+5V'])
        for p in [('J4', '2'), ('U3', 'IN-'), ('U3', 'OUT-'), ('C2', '2'), ('U4', 'GND')]:
            self.assertIn(p, n['GND'])

    def test_modem_uart(self):
        n = self.b.NETS
        self.assertEqual(set(n['MODEM_TX']), {('U4', 'TXD'), ('U1', common.gpio_pin('GPIO20'))})
        self.assertEqual(set(n['MODEM_RX']), {('U1', common.gpio_pin('GPIO21')), ('R2', '1')})
        self.assertEqual(set(n['MODEM_RX_R']), {('R2', '2'), ('U4', 'RXD')})

    def test_modem_boot_jumper_and_gpio2_testpad(self):
        n = self.b.NETS
        self.assertEqual(set(n['MODEM_BOOT']), {('U4', 'BOOT'), ('JP1', '1')})
        self.assertIn(('JP1', '2'), n['GND'])
        self.assertEqual(set(n['GPIO2_TP']), {('U1', common.gpio_pin('GPIO2')), ('TP1', '1')})

    def test_modem_unused_pins_unconnected(self):
        for p in ('NET', 'RING', 'DTR', 'MICP', 'MICN', 'SPKP', 'SPKN'):
            self.assertIsNone(common.pin_net(self.b.NETS, 'U4', p))

    def test_board_size_fits_panel(self):
        # Панель 100×100: GSM 60×58 + BASE 38×48 (повернута) поруч, під ними дві BASE 48×38.
        self.assertLessEqual(self.b.BOARD.width, 60.0)
        self.assertLessEqual(self.b.BOARD.height, 58.0)

    def test_meta(self):
        self.assertEqual(self.b.META['title'], 'AIR ALERT v2 GSM')
