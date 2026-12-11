"""Select and dispatch one relative motor move, with idempotent operator receipts."""

import json
from ..db import Refused, identity, packed, seal
from ..motor import move, observation, steps_between
from ..sleeve import tape_at

# Default adoption promise for an order that does not name a policy.
# Forward feed keeps the same-side pre-tension; it may spend a few extra steps.
DEFAULT_POLICY = 'preload'
POLICIES = ('preload', 'shortest')


def target_detent(phase, gauge):
    """Translate a tape peak (a physical phase) into the live encoder frame."""
    return (gauge['hand'] * (phase - gauge['origin'])) % gauge['width']


def choose(peaks, gauge, current, policy):
    """Pick the peak with the least travel; ties break the same way every replay.

    ``preload`` only ever feeds forward, keeping the same-side pre-tension.
    ``shortest`` may take the shorter arc, which can run against forward feed.
    A distance tie goes to forward feed, then to the lowest physical phase.
    """
    reverse = policy == 'shortest'
    candidates = []
    for physical in sorted(peaks):
        steps = steps_between(current, physical, gauge, reverse)
        candidates.append((abs(steps), steps * gauge['hand'] < 0, physical, steps))
    _, _, want, steps = min(candidates)
    return want, steps


def align(db, name, operation, policy=None):
    identity(operation, 'operation')
    if policy is None:
        policy = DEFAULT_POLICY
    if policy not in POLICIES:
        raise Refused('unknown movement policy')
    with db:
        db.execute('BEGIN IMMEDIATE')
        gauge = observation(db, name)
        prior = db.execute('SELECT body, policy FROM impressions WHERE station=? AND operation=?',
                           (name, operation)).fetchone()
        if prior is not None:
            if prior['policy'] != policy:
                raise Refused('operation was recorded under another policy')
            return json.loads(prior['body'])
        spec = tape_at(db, gauge['tape'])
        # The paper's real phase is the only valid start; the requested
        # target never stands in for the measured landing.
        start = gauge['physical']
        phase, steps = choose(spec['peaks'], gauge, start, policy)
        actual, landed = move(db, name, steps)
        measured = spec['values'][actual]
        serial = db.execute('SELECT COALESCE(MAX(serial), 0)+1 FROM impressions WHERE station=?', (name,)).fetchone()[0]
        row = dict(station=name, operation=operation, policy=policy, serial=serial, epoch=gauge['epoch'],
                   tape=spec['stamp'], physical_before=gauge['physical'], start_detent=gauge['detent'],
                   target_detent=target_detent(phase, gauge), target_phase=phase, steps=steps, travel=abs(steps),
                   reversed=steps * gauge['hand'] < 0, landed_detent=landed, landed_phase=actual,
                   score=measured, gate='accepted' if measured == spec['top'] else 'blocked')
        row['receipt'] = seal(row)
        db.execute('INSERT INTO impressions VALUES (?, ?, ?, ?, ?)', (name, operation, serial, policy, packed(row)))
        return row


def history(db, name):
    observation(db, name)
    records = db.execute('SELECT body FROM impressions WHERE station=? ORDER BY serial', (name,))
    return [json.loads(row['body']) for row in records]
