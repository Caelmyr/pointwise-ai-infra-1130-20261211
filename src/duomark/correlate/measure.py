"""Explain the observed spectrum and locate missing overlap without altering the tape."""

from collections import Counter
from ..capture import bins, read_ring
from ..db import Refused, count
from .scan import compile_ring


def rank_lags(db, name, limit):
    report = compile_ring(db, name)
    count(limit, 'ranked phase count', 1, report['width'])
    ordered = sorted(enumerate(report['values']), key=lambda row: (-row[1], row[0]))
    return dict(ring=name, basis=report['basis'], positions=[dict(phase=index, signal=value)
                for index, value in ordered[:limit]], tied_maxima=len(report['peaks']))


def overlap(db, name, phase):
    ring = read_ring(db, name)
    width = ring['width']
    count(phase, 'physical phase', 0, width - 1)
    readings = {(row['side'], row['slot']): row for row in bins(db, name)}
    uses = Counter()
    groups = Counter()
    for slot in range(width):
        left = readings.get(('master', slot))
        right = readings.get(('camera', (slot + phase) % width))
        if left is None or right is None:
            uses['missing'] += 1
        elif left['part'] != right['part']:
            uses['cross_piece'] += 1
        else:
            uses['same_piece'] += 1
            groups[left['part']] += 1
    return dict(ring=name, basis=ring['basis'], phase=phase, missing=uses['missing'],
                same_piece=uses['same_piece'], cross_piece=uses['cross_piece'], contributors=dict(groups))


def compare_tracks(db, first, second):
    left = compile_ring(db, first)
    right = compile_ring(db, second)
    if left['width'] != right['width']:
        raise Refused('cannot compare rings of different widths')
    drift = []
    for phase, (a, b) in enumerate(zip(left['values'], right['values'], strict=True)):
        if a != b:
            drift.append(dict(phase=phase, left=a, right=b, difference=b-a))
    return dict(left=first, right=second, equal_basis=left['basis'] == right['basis'],
                common_peaks=sorted(set(left['peaks']) & set(right['peaks'])), differences=drift)


def runs(values, select):
    """Return circular runs as a start position and length, including the seam."""
    size = len(values)
    selected = [select(value) for value in values]
    if not any(selected):
        return []
    if all(selected):
        return [[0, size]]
    result = []
    for index, yes in enumerate(selected):
        if not yes or selected[index - 1]:
            continue
        length = 1
        while selected[(index + length) % size]:
            length += 1
        result.append([index, length])
    return result


def contours(db, name, tolerance):
    track = compile_ring(db, name)
    values = track['values']
    width = track['width']
    count(tolerance, 'tolerance', 0, width << 31)
    boundary = track['top'] - tolerance
    spans = runs(values, lambda signal: signal >= boundary)
    return dict(ring=name, top=track['top'], threshold=boundary, spans=spans,
                exposed=sum(length for _, length in spans), stamp_source=track['basis'])
