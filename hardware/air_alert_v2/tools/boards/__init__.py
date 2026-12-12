"""Опис плат v2. load('base') / load('gsm') повертає модуль з META, PARTS, NETS, BOARD, TRACKS, VIAS, PAD_XY."""
import importlib

NAMES = ('base', 'gsm')


def load(name: str):
    if name not in NAMES:
        raise ValueError(f'unknown board {name!r}, expected one of {NAMES}')
    return importlib.import_module(f'tools.boards.{name}')
