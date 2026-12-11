"""Compare tracks and enumerate visually equivalent press phases."""

from .tape import tape_at
from ..db import Refused, count


def compare(db, first, second):
    a = tape_at(db, first)
    b = tape_at(db, second)
    if a['width'] != b['width']:
        raise Refused('different circumference widths')
    values = list(zip(a['values'], b['values'], strict=True))
    drift = [{'phase': phase, 'first': x, 'second': y} for phase, (x,y) in enumerate(values) if x != y]
    return dict(first=a['stamp'], second=b['stamp'], same_basis=a['basis'] == b['basis'],
                same_maximum=a['top'] == b['top'], deltas=drift)


def plateau(db, name, phase, tolerance):
    tape = tape_at(db, name)
    width = tape['width']
    count(phase, 'phase', 0, width - 1)
    count(tolerance, 'nonnegative signal tolerance', 0, width << 31)
    reference = tape['values'][phase]
    matches = []
    for position, signal in enumerate(tape['values']):
        if abs(signal - reference) <= tolerance:
            forward = (position - phase) % width
            matches.append(dict(phase=position, signal=signal, forward=forward, backward=(phase-position) % width))
    return dict(tape=name, stamp=tape['stamp'], phase=phase, reference=reference, matches=matches)


def phase_histogram(db, name):
    tape = tape_at(db, name)
    groups = {}
    for phase, signal in enumerate(tape['values']):
        groups.setdefault(signal, []).append(phase)
    ranked = [dict(signal=signal, phases=groups[signal], count=len(groups[signal]))
              for signal in sorted(groups, reverse=True)]
    return dict(tape=name, width=tape['width'], stamp=tape['stamp'], bands=ranked)


def crossing(db, name, start, direction, minimum):
    tape = tape_at(db, name)
    width = tape['width']
    count(start, 'start phase', 0, width - 1)
    count(minimum, 'threshold', -(width << 30), width << 30)
    if type(direction) is not int or direction not in (-1, 1):
        raise Refused('track traversal must use a single orientation')
    for moved in range(width):
        point = (start + direction * moved) % width
        score = tape['values'][point]
        if score >= minimum:
            return dict(tape=name, stamp=tape['stamp'], found=True, phase=point, travel=moved, signal=score)
    return dict(tape=name, stamp=tape['stamp'], found=False, phase=None, travel=None, signal=None)


def station_users(db, name):
    tape = tape_at(db, name)
    rows = db.execute('SELECT name, epoch, physical, hand FROM stations WHERE tape=? ORDER BY name', (name,)).fetchall()
    users = []
    for press in rows:
        physical = press['physical']
        users.append(dict(dict(press), signal=tape['values'][physical], at_peak=physical in tape['peaks']))
    return dict(tape=name, stamp=tape['stamp'], users=users)
