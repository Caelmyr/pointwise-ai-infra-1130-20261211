"""Calculate the signed phase response in a fixed positive physical direction."""

from collections import defaultdict
from ..capture import bins, read_ring
from ..db import Refused


def add_pairs(width, master, camera, into):
    for index, left in master:
        for other, right in camera:
            into[(other - index) % width] += left * right


def response(width, rows):
    profiles = defaultdict(lambda: {'master': [], 'camera': []})
    for row in rows:
        profiles[row['part']][row['side']].append((row['slot'], row['amplitude']))
    totals = [0] * width
    for piece in profiles.values():
        add_pairs(width, piece['master'], piece['camera'], totals)
    return totals


def maxima(values):
    top = max(values)
    phases = [index for index, signal in enumerate(values) if signal == top]
    return top, phases


def compile_ring(db, name):
    ring = read_ring(db, name)
    if ring['basis'] is None:
        raise Refused('seal the ring before compiling')
    counts = response(ring['width'], bins(db, name))
    top, peaks = maxima(counts)
    return dict(width=ring['width'], ring=name, basis=ring['basis'], values=counts, top=top, peaks=peaks)
