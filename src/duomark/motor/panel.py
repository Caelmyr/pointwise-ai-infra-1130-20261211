"""Physical latch and its independent, numbered encoder observations."""

from ..db import Refused, count, find, identity, packed
from ..sleeve import tape_at


def frame(origin, hand, width):
    count(origin, 'encoder zero', 0, width - 1)
    if type(hand) is not int or hand not in (-1, 1):
        raise Refused('encoder direction must be +1 or -1')
    return origin, hand


def detent_at(physical, origin, hand, width):
    return (hand * (physical - origin)) % width


def phase_at(detent, origin, hand, width):
    return (origin + hand * detent) % width


def station(db, name):
    identity(name, 'station')
    return find(db, 'SELECT * FROM stations WHERE name=?', name)


def observation(db, name):
    press = station(db, name)
    tape = tape_at(db, press['tape'])
    physical = press['physical']
    detent = detent_at(physical, press['origin'], press['hand'], tape['width'])
    return dict(station=name, physical=physical, detent=detent, width=tape['width'], tape=press['tape'],
                stamp=tape['stamp'], origin=press['origin'], hand=press['hand'], epoch=press['epoch'])


def boot(db, name, mounted, physical, origin, hand):
    identity(name, 'station')
    tape = tape_at(db, mounted)
    width = tape['width']
    count(physical, 'physical latch', 0, width - 1)
    frame(origin, hand, width)
    with db:
        inserted = db.execute('INSERT OR IGNORE INTO stations VALUES (?, ?, ?, ?, ?, 0)',
                              (name, mounted, physical, origin, hand)).rowcount
        if not inserted:
            raise Refused('station already installed')
        report = observation(db, name)
        db.execute('INSERT INTO index_changes VALUES (?, 0, ?)', (name, packed(report)))
    return report


def reindex(db, name, origin, hand):
    with db:
        db.execute('BEGIN IMMEDIATE')
        before = observation(db, name)
        frame(origin, hand, before['width'])
        period = before['epoch'] + 1
        db.execute('UPDATE stations SET origin=?, hand=?, epoch=? WHERE name=?', (origin, hand, period, name))
        after = observation(db, name)
        db.execute('INSERT INTO index_changes VALUES (?, ?, ?)', (name, period, packed(after)))
    return after


def move(db, name, steps):
    """Apply a relative command against the real latch and return its observed landing."""
    before = observation(db, name)
    width = before['width']
    count(steps, 'relative steps', -(width - 1), width - 1)
    landed = (before['detent'] + steps) % width
    actual = phase_at(landed, before['origin'], before['hand'], width)
    db.execute('UPDATE stations SET physical=? WHERE name=?', (actual, name))
    return actual, landed


def steps_between(start, physical, gauge, reverse):
    """Relative commands that carry the paper from ``start`` to ``physical``.

    Both endpoints are physical phases.  The encoder frame only decides the
    sign of the command: a positive physical displacement needs ``hand``
    steps, so a negative detent count can still be forward feed.  ``reverse``
    permits the shorter arc, which may run against the forward feed direction.
    """
    width = gauge['width']
    forward = (physical - start) % width
    if reverse:
        backward = forward - width
        if abs(backward) < forward:
            return gauge['hand'] * backward
    return gauge['hand'] * forward
