"""Canonical press tapes remain available to a press without the scan database."""

import json
from ..correlate import compile_ring, maxima
from ..db import Refused, count, find, identity, packed, seal


def make_tape(db, name):
    data = compile_ring(db, name)
    return dict(data, stamp=seal(data))


def check(data):
    keys = {'ring', 'width', 'basis', 'values', 'top', 'peaks', 'stamp'}
    if not isinstance(data, dict) or data.keys() != keys:
        raise Refused('invalid tape fields')
    identity(data['ring'], 'ring')
    width = count(data['width'], 'ring width', 2, 256)
    for field in ('basis', 'stamp'):
        value = data[field]
        if not isinstance(value, str) or len(value) != 64 or any(c not in '0123456789abcdef' for c in value):
            raise Refused(f'invalid {field}')
    values = data['values']
    if not isinstance(values, list) or len(values) != width:
        raise Refused('tape has incorrect width')
    for signal in values:
        count(signal, 'signal', -(width << 30), width << 30)
    top, peaks = maxima(values)
    stored = data['peaks']
    if not isinstance(stored, list) or any(type(point) is not int for point in stored):
        raise Refused('peak positions must be integer coordinates')
    if type(data['top']) is not int or data['top'] != top or stored != peaks:
        raise Refused('tape peak index disagrees with track')
    body = {name: data[name] for name in keys - {'stamp'}}
    if seal(body) != data['stamp']:
        raise Refused('tape stamp does not match track')
    return data


def mount(db, name, tape):
    identity(name, 'tape')
    body = check(tape)
    with db:
        db.execute('INSERT OR IGNORE INTO press_tapes VALUES (?, ?, ?)',
                   (name, packed(body), body['stamp']))
        old = find(db, 'SELECT stamp FROM press_tapes WHERE name=?', name)
        if old['stamp'] != body['stamp']:
            raise Refused('tape name already points to another track')
    return dict(name=name, width=body['width'], stamp=body['stamp'])


def tape_at(db, name):
    identity(name, 'tape')
    entry = find(db, 'SELECT body FROM press_tapes WHERE name=?', name)
    return json.loads(entry['body'])


def density(db, name, phase):
    tape = tape_at(db, name)
    count(phase, 'physical phase', 0, tape['width'] - 1)
    return dict(tape=name, stamp=tape['stamp'], phase=phase, signal=tape['values'][phase], top=tape['top'],
                peak=phase in tape['peaks'])
