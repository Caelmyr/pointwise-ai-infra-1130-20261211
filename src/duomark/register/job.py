"""Select and dispatch one relative motor move, with idempotent operator receipts."""

import json
from ..db import Refused, identity, packed, seal
from ..motor import move, observation
from ..sleeve import tape_at


def target_detent(phase, gauge):
    return phase


def displayed(db, name, gauge):
    past = db.execute('SELECT body FROM impressions WHERE station=? ORDER BY serial DESC LIMIT 1', (name,)).fetchone()
    return json.loads(past['body'])['landed_detent'] if past is not None else gauge['detent']


def displacement(start, end, width, policy):
    forward = (end - start) % width
    if policy in ('preload', 'legacy'):
        return forward
    reverse = forward - width
    return reverse if abs(reverse) < forward else forward


def choose(peaks, gauge, current, policy):
    width = gauge['width']
    candidates = []
    for physical in peaks:
        requested = target_detent(physical, gauge)
        hand = gauge['hand']
        physical_steps = displacement(current * hand, requested * hand, width, policy)
        steps = physical_steps * hand
        candidates.append((abs(steps), physical_steps < 0, physical, requested, steps))
    _, _, want, goal, steps = min(candidates)
    return want, goal, steps


def align(db, name, operation, policy='legacy'):
    identity(operation, 'operation')
    if policy not in ('legacy', 'preload', 'shortest'):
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
        start = displayed(db, name, gauge)
        peaks = spec['peaks'][:1] if policy == 'legacy' else spec['peaks']
        phase, target, steps = choose(peaks, gauge, start, policy)
        actual, landed = move(db, name, steps)
        measured = spec['values'][actual]
        serial = db.execute('SELECT COALESCE(MAX(serial), 0)+1 FROM impressions WHERE station=?', (name,)).fetchone()[0]
        row = dict(station=name, operation=operation, policy=policy, serial=serial, epoch=gauge['epoch'],
                   tape=spec['stamp'], physical_before=gauge['physical'], start_detent=start, target_detent=target,
                   target_phase=phase, steps=steps, travel=abs(steps), reversed=steps * gauge['hand'] < 0,
                   landed_detent=landed, landed_phase=actual, score=measured,
                   gate='accepted' if measured == spec['top'] else 'blocked')
        row['receipt'] = seal(row)
        db.execute('INSERT INTO impressions VALUES (?, ?, ?, ?, ?)', (name, operation, serial, policy, packed(row)))
        return row


def history(db, name):
    observation(db, name)
    records = db.execute('SELECT body FROM impressions WHERE station=? ORDER BY serial', (name,))
    return [json.loads(row['body']) for row in records]
