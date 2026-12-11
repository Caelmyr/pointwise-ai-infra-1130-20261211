"""Calculate the signed phase response in a fixed positive physical direction."""

from ..capture import bins, read_ring
from ..db import Refused


def add_pairs(width, master, camera, into):
    for index, left in master:
        for other, right in camera:
            into[(other - index) % width] += left * right


def response(width, rows):
    """Score every phase over the whole circumference.

    Piece cuts are transport details, not physical boundaries.  A master slot
    from one piece and a camera slot from another still describe the same
    template/scan pair, so every physical slot contributes exactly once.
    Missing slots stay absent, which is the same as multiplying by zero.
    """
    profiles = {'master': [], 'camera': []}
    for row in rows:
        profiles[row['side']].append((row['slot'], row['amplitude']))
    totals = [0] * width
    add_pairs(width, profiles['master'], profiles['camera'], totals)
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
