"""Physical-slot receipt; the frozen identity excludes transport envelopes."""

import json
from ..db import Refused, count, find, identity, packed, seal

SIDES = ('master', 'camera')
RING_MAX = 256


def open_ring(db, name, width):
    identity(name, 'ring')
    count(width, 'ring width', 2, RING_MAX)
    with db:
        db.execute('INSERT OR IGNORE INTO rings VALUES (?, ?, NULL)', (name, width))
        entry = find(db, 'SELECT width, basis FROM rings WHERE name=?', name)
        if entry['width'] != width:
            raise Refused('ring already has a different width')
    return dict(ring=name, width=width, basis=entry['basis'])


def read_ring(db, name):
    identity(name, 'ring')
    return find(db, 'SELECT * FROM rings WHERE name=?', name)


def bins(db, name):
    return db.execute('SELECT side, slot, amplitude, part FROM bins WHERE ring=? ORDER BY side, slot',
                      (name,)).fetchall()


def checked(samples, width):
    if not isinstance(samples, list) or len(samples) > 4 * RING_MAX:
        raise Refused('piece must be a list of up to 1024 bins')
    accepted = {}
    for row in samples:
        if row is None:
            continue
        if not isinstance(row, dict) or row.keys() != {'side', 'slot', 'amplitude'}:
            raise Refused('slot requires side, slot and amplitude')
        side = row['side']
        if side not in SIDES:
            raise Refused('unknown scanner side')
        slot = count(row['slot'], 'slot', 0, width - 1)
        amplitude = count(row['amplitude'], 'amplitude', -32768, 32767)
        if accepted.setdefault((side, slot), amplitude) != amplitude:
            raise Refused('conflicting slot inside piece')
    return [(side, slot, amp) for (side, slot), amp in sorted(accepted.items())]


def put_piece(db, name, part, samples):
    identity(part, 'piece')
    with db:
        db.execute('BEGIN IMMEDIATE')
        ring = read_ring(db, name)
        manifest = checked(samples, ring['width'])
        fingerprint = seal(manifest)
        stored = db.execute('SELECT fingerprint, receipt FROM pieces WHERE ring=? AND part=?', (name, part)).fetchone()
        if stored is not None:
            if stored['fingerprint'] != fingerprint:
                raise Refused('piece identity conflicts with prior contents')
            return dict(json.loads(stored['receipt']), repeated=True)
        existing = {(row['side'], row['slot']): row['amplitude'] for row in bins(db, name)}
        updates = []
        for side, slot, amplitude in manifest:
            pair = side, slot
            if pair in existing:
                if existing[pair] != amplitude:
                    raise Refused('slot conflicts with frozen physical reading')
                continue
            if ring['basis'] is not None:
                raise Refused('cannot accept new slots after sealing')
            updates.append((name, side, slot, amplitude, part))
        result = dict(ring=name, piece=part, seen=len(manifest), accepted=len(updates), repeated=False)
        if ring['basis'] is None:
            db.execute('INSERT INTO pieces VALUES (?, ?, ?, ?)', (name, part, fingerprint, packed(result)))
            db.executemany('INSERT INTO bins VALUES (?, ?, ?, ?, ?)', updates)
        return result


def freeze(db, name):
    with db:
        db.execute('BEGIN IMMEDIATE')
        ring = read_ring(db, name)
        observations = [(row['side'], row['slot'], row['amplitude']) for row in bins(db, name)]
        if {side for side, _, _ in observations} != set(SIDES):
            raise Refused('both scanner sides need at least one observed slot')
        basis = seal([ring['width'], observations])
        db.execute('UPDATE rings SET basis=? WHERE name=?', (basis, name))
    return dict(ring=name, width=ring['width'], basis=basis, observed=len(observations))
