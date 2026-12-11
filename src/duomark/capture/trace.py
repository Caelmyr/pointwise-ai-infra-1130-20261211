"""Measure sleeve coverage and preserve operators' access to intake receipts."""

import json
from .intake import SIDES, bins, read_ring
from ..db import Refused, count, find, identity, seal


def intake_receipt(db, name, part):
    read_ring(db, name)
    identity(part, 'piece')
    item = find(db, 'SELECT fingerprint, receipt FROM pieces WHERE ring=? AND part=?', name, part)
    return dict(json.loads(item['receipt']), fingerprint=item['fingerprint'])


def gaps(present, width):
    missing = []
    start = None
    for slot in range(width + 1):
        if slot < width and slot not in present:
            if start is None:
                start = slot
        elif start is not None:
            missing.append([start, slot])
            start = None
    return missing


def coverage(db, name):
    state = read_ring(db, name)
    width = state['width']
    observed = {side: {} for side in SIDES}
    for row in bins(db, name):
        observed[row['side']][row['slot']] = row['amplitude']
    result = {}
    for side, values in observed.items():
        result[side] = dict(slots=len(values), missing=gaps(values, width),
                            explicit_zero=sum(value == 0 for value in values.values()),
                            negatives=sum(value < 0 for value in values.values()))
    return dict(name=name, width=width, sealed=state['basis'] is not None, sides=result)


def window(db, name, side, start, length):
    state = read_ring(db, name)
    width = state['width']
    if side not in SIDES:
        raise Refused('unknown scanner side')
    count(start, 'window start', 0, width - 1)
    count(length, 'window length', 1, width)
    entries = {row['slot']: row for row in bins(db, name) if row['side'] == side}
    result = []
    for offset in range(length):
        slot = (start + offset) % width
        found = entries.get(slot)
        if found is None:
            result.append(dict(slot=slot, amplitude=0, recorded=False, piece=None))
        else:
            result.append(dict(slot=slot, amplitude=found['amplitude'], recorded=True, piece=found['part']))
    return dict(ring=name, basis=state['basis'], side=side, slots=result)


def verify(db, name):
    ring = read_ring(db, name)
    rows = [(row['side'], row['slot'], row['amplitude']) for row in bins(db, name)]
    calculated = seal([ring['width'], rows])
    return dict(name=name, recorded=ring['basis'], computed=calculated, intact=calculated == ring['basis'], size=len(rows))


def receipts(db, name, after='', limit=20):
    base = read_ring(db, name)
    if after:
        identity(after, 'previous piece')
    count(limit, 'page size', 1, 100)
    found = db.execute('SELECT part, fingerprint, receipt FROM pieces WHERE ring=? AND part>? ORDER BY part LIMIT ?',
                       (name, after, limit + 1)).fetchall()
    return dict(name=name, sealed=base['basis'] is not None,
                receipts=[dict(json.loads(row['receipt']), fingerprint=row['fingerprint']) for row in found[:limit]],
                next=found[limit-1]['part'] if len(found) > limit else None)


def revision_difference(db, left, right):
    a = read_ring(db, left)
    b = read_ring(db, right)
    if a['width'] != b['width']:
        raise Refused('scan revisions must share a circumference')
    left_bins = {(row['side'], row['slot']): row['amplitude'] for row in bins(db, left)}
    right_bins = {(row['side'], row['slot']): row['amplitude'] for row in bins(db, right)}
    changes = []
    for side, slot in sorted(left_bins.keys() | right_bins.keys()):
        previous, later = left_bins.get((side, slot)), right_bins.get((side, slot))
        if previous != later:
            changes.append(dict(side=side, slot=slot, first=previous, second=later))
    return dict(first=a['basis'], second=b['basis'], width=a['width'], shifts=changes)
