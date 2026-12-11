"""Compact scanner and press fixtures for service tests."""

from contextlib import closing
import unittest

from duomark import capture, motor, sleeve
from duomark.db import connect


def w(side, slot, amplitude):
    return dict(side=side, slot=slot, amplitude=amplitude)


FOUR = [w('master', 0, 1), w('master', 2, 2), w('camera', 1, 1), w('camera', 3, 2)]
EIGHT = [w('master', 0, 1), w('master', 4, 1), w('camera', 1, 1), w('camera', 5, 1)]


def build(db, name='scan', width=4, pieces=None, ready=True):
    capture.open_ring(db, name, width)
    if pieces is None:
        pieces = [FOUR]
    for index, batch in enumerate(pieces):
        capture.put_piece(db, name, f'batch-{index}', batch)
    return capture.freeze(db, name) if ready else None


def start(db, name='press', mounted='tape', ring='scan', physical=0, origin=0, hand=1):
    packet = sleeve.make_tape(db, ring)
    sleeve.mount(db, mounted, packet)
    return motor.boot(db, name, mounted, physical, origin, hand)


class Work(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(closing(connect(':memory:')))
