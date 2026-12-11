"""Signed brightness ranges, moments and fixed-sector readouts for a scan."""

from ..capture import SIDES, bins, read_ring
from ..db import Refused, count
from .scan import compile_ring


def scanner_levels(db, name):
    state = read_ring(db, name)
    values = {side: [] for side in SIDES}
    for row in bins(db, name):
        values[row['side']].append(row['amplitude'])
    stats = {}
    for side, samples in values.items():
        stats[side] = dict(samples=len(samples), sum=sum(samples), energy=sum(value * value for value in samples),
                           lowest=min(samples, default=None), highest=max(samples, default=None))
    return dict(ring=name, basis=state['basis'], width=state['width'], sides=stats)


def strongest(db, name, start, length):
    track = compile_ring(db, name)
    width = track['width']
    count(start, 'sector start', 0, width - 1)
    count(length, 'sector length', 1, width)
    sector = [(start + offset) % width for offset in range(length)]
    values = [track['values'][phase] for phase in sector]
    if not values:
        raise Refused('sector has no positions')
    high = max(values)
    return dict(ring=name, start=start, width=width, sector=sector, high=high,
                phases=[phase for phase, value in zip(sector, values, strict=True) if value == high],
                global_high=track['top'])


def peak_margin(db, name):
    track = compile_ring(db, name)
    competitors = [value for value in track['values'] if value != track['top']]
    runner_up = max(competitors) if competitors else None
    side_info = scanner_levels(db, name)['sides']
    return dict(ring=name, stamp=track['basis'], peaks=track['peaks'], top=track['top'], next_signal=runner_up,
                margin=track['top']-runner_up if runner_up is not None else None,
                zero_energy=[side for side, signal in side_info.items() if not signal['energy']])


def reverse_pair_diagnostic(db, name):
    track = compile_ring(db, name)
    width = track['width']
    first_half = []
    fixed = []
    for phase, observed in enumerate(track['values']):
        inverse = (-phase) % width
        if inverse == phase:
            fixed.append(dict(phase=phase, signal=observed))
        elif phase < inverse:
            other = track['values'][inverse]
            first_half.append(dict(positive=phase, negative=inverse, sum=observed+other, contrast=observed-other))
    return dict(ring=name, width=width, basis=track['basis'], fixed=fixed, pairs=first_half)
