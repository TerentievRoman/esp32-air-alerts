"""Плата BASE: ESP32-C3 SuperMini, DFPlayer Mini, екран ST7789. Живлення з USB-C SuperMini."""
from tools.boards.common import (Board, Part, SubFootprint, Track, Via, PIN_PITCH, SOCKET_1X08, R_AXIAL,
                                 TERMINAL_2, JACK, SUPERMINI_PINS, DFPLAYER_PINS, LCD_PINS,
                                 SUPERMINI_ROW_PITCH, DFPLAYER_ROW_PITCH, gpio_pin)

META = {'project': 'air_alert_base', 'title': 'AIR ALERT v2 BASE', 'variant': 'BASE', 'rev': 'v2',
        'date': '2026-12-12'}

BOARD = Board(width=60.0, height=40.0, corner_radius=1.0, holes=[])


def common_parts():
    """Деталі, спільні для BASE і GSM (розміщення задає кожна плата окремо)."""
    return [
        Part('U1', 'ESP32-C3 SuperMini', 'aa:ESP32C3_SuperMini', 'aa:ESP32C3_SuperMini', SUPERMINI_PINS,
             sch_at=(60.96, 81.28)),
        Part('U2', 'DFPlayer Mini', 'aa:DFPlayer_Mini', 'aa:DFPlayer_Mini', DFPLAYER_PINS, sch_at=(160.02, 81.28)),
        Part('R1', '1k', 'aa:R', R_AXIAL, {'1': '1', '2': '2'}, sch_at=(111.76, 71.12)),
        Part('J1', 'Audio 3.5mm', 'aa:AudioJack3', JACK, {'S': 'SLEEVE', 'T': 'TIP', 'R': 'RING'},
             sch_at=(231.14, 60.96)),
        Part('J2', 'SPK', 'aa:Conn_01x02', TERMINAL_2, {'1': 'SPK1', '2': 'SPK2'}, sch_at=(231.14, 101.6)),
        # Розв'язка +5V біля DFPlayer: імпульсний струм підсилювача і SD.
        Part('C1', '220u/10V', 'aa:C_pol', 'Capacitor_THT:CP_Radial_D6.3mm_P2.50mm', {'1': '+', '2': '-'},
             sch_at=(139.7, 50.8)),
        Part('J3', 'ST7789 1.47"', 'aa:LCD_ST7789', SOCKET_1X08, LCD_PINS, sch_at=(60.96, 152.4)),
    ]


def common_nets():
    g = gpio_pin
    return {
        '+5V': [('U1', '1'), ('U2', '1'), ('C1', '1')],
        '+3V3': [('U1', '3'), ('J3', '2')],
        'GND': [('U1', '2'), ('U2', '7'), ('U2', '10'), ('J1', 'S'), ('J3', '1'), ('C1', '2')],
        'UART_TX': [('U1', g('GPIO1')), ('R1', '1')],
        'UART_TX_R': [('R1', '2'), ('U2', '2')],
        'UART_RX': [('U2', '3'), ('U1', g('GPIO0'))],
        'DAC_L': [('U2', '5'), ('J1', 'T')],
        'DAC_R': [('U2', '4'), ('J1', 'R')],
        'SPK1': [('U2', '6'), ('J2', '1')],
        'SPK2': [('U2', '8'), ('J2', '2')],
        'LCD_SCL': [('J3', '3'), ('U1', g('GPIO6'))],
        'LCD_SDA': [('J3', '4'), ('U1', g('GPIO7'))],
        'LCD_RES': [('J3', '5'), ('U1', g('GPIO3'))],
        'LCD_DC': [('J3', '6'), ('U1', g('GPIO4'))],
        'LCD_CS': [('J3', '7'), ('U1', g('GPIO10'))],
        'LCD_BL': [('J3', '8'), ('U1', g('GPIO5'))],
    }


PARTS = common_parts()
NETS = common_nets()
TRACKS: list = []
VIAS: list = []
PAD_XY: dict = {}
