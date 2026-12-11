"""The press desk keeps mounted tape identity and can inspect seam windows."""

from .tape import check, tape_at
from ..db import Refused, count, identity


def manifest(db, after=None, limit=20):
    if after is not None:
        identity(after, 'after')
    count(limit, 'page size', 1, 100)
    records = db.execute('SELECT name FROM press_tapes WHERE name>? ORDER BY name LIMIT ?',
                         (after or '', limit + 1)).fetchall()
    result = []
    for row in records[:limit]:
        tape = tape_at(db, row['name'])
        result.append(dict(name=row['name'], ring=tape['ring'], width=tape['width'],
                           stamp=tape['stamp'], peaks=len(tape['peaks'])))
    return dict(archives=result, after=result[-1]['name'] if len(records) > limit else None)


def strip(db, name, phase, length):
    tape = tape_at(db, name)
    width = tape['width']
    count(phase, 'start phase', 0, width - 1)
    count(length, 'strip size', 1, width)
    positions = [(phase + offset) % width for offset in range(length)]
    signals = [dict(phase=position, signal=tape['values'][position], peak=position in tape['peaks'])
               for position in positions]
    return dict(tape=name, stamp=tape['stamp'], from_phase=phase, positions=signals)


def verify_local(db, name, expected):
    tape = check(tape_at(db, name))
    if not isinstance(expected, str) or len(expected) != 64:
        raise Refused('expected dispatch stamp must be a full identifier')
    station_count = db.execute('SELECT COUNT(*) FROM stations WHERE tape=?', (name,)).fetchone()[0]
    return dict(name=name, width=tape['width'], matches=tape['stamp'] == expected, stamp=tape['stamp'],
                expected=expected, ring=tape['ring'], mounted_stations=station_count)


def reread(db, name):
    """Recalculate the two peak endpoints from a stored tape's literal samples."""
    tape = check(tape_at(db, name))
    first, last = tape['peaks'][0], tape['peaks'][-1]
    return dict(name=name, width=tape['width'], stamp=tape['stamp'], first_peak=first, last_peak=last,
                seam_gap=(first-last) % tape['width'], top=tape['top'])
