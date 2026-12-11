"""Encoder-frame inspection kept separate from actual movement and the command book."""

import json
from .panel import detent_at, observation, phase_at
from ..db import count, find


def epoch_at(db, name, epoch):
    now = observation(db, name)
    count(epoch, 'epoch number', 0, now['epoch'])
    row = find(db, 'SELECT body FROM index_changes WHERE station=? AND epoch=?', name, epoch)
    return json.loads(row['body'])


def epochs(db, name, after=-1, limit=20):
    head = observation(db, name)
    count(after, 'starting epoch', -1, head['epoch'])
    count(limit, 'page size', 1, 100)
    rows = db.execute('SELECT epoch, body FROM index_changes WHERE station=? AND epoch>? ORDER BY epoch LIMIT ?',
                      (name, after, limit + 1)).fetchall()
    visible = [json.loads(row['body']) for row in rows[:limit]]
    return dict(station=name, frames=visible, current=head['epoch'],
                after=visible[-1]['epoch'] if len(rows) > limit else None)


def wheel(db, name):
    gauge = observation(db, name)
    width = gauge['width']
    positions = []
    for detent in range(width):
        physical = phase_at(detent, gauge['origin'], gauge['hand'], width)
        positions.append(dict(detent=detent, physical=physical, at_latch=physical == gauge['physical']))
    return dict(station=name, epoch=gauge['epoch'], positions=positions)


def translate(db, name, old, detent):
    previous = epoch_at(db, name, old)
    now = observation(db, name)
    width = now['width']
    count(detent, 'original detent', 0, width - 1)
    physical = phase_at(detent, previous['origin'], previous['hand'], width)
    converted = detent_at(physical, now['origin'], now['hand'], width)
    return dict(station=name, original_epoch=old, current_epoch=now['epoch'], physical=physical,
                previous=detent, current=converted)


def frame_transitions(db, name):
    gauge = observation(db, name)
    rows = db.execute('SELECT body FROM index_changes WHERE station=? ORDER BY epoch', (name,)).fetchall()
    states = [json.loads(row['body']) for row in rows]
    result = []
    for previous, current in zip(states, states[1:]):
        physical = current['physical']
        pre_change = detent_at(physical, previous['origin'], previous['hand'], gauge['width'])
        result.append(dict(epoch=current['epoch'], previous=previous['epoch'], previous_origin=previous['origin'],
                           origin=current['origin'], physical=physical, before=pre_change,
                           after=current['detent'], orientation_changed=previous['hand'] != current['hand']))
    return dict(station=name, width=gauge['width'], current_epoch=gauge['epoch'], transitions=result)


def check_frame(db, name, physical):
    gauge = observation(db, name)
    width = gauge['width']
    count(physical, 'physical phase', 0, width-1)
    position = detent_at(physical, gauge['origin'], gauge['hand'], width)
    roundtrip = phase_at(position, gauge['origin'], gauge['hand'], width)
    return dict(station=name, epoch=gauge['epoch'], physical=physical, detent=position,
                same_position=roundtrip==physical, at_latch=gauge['physical']==roundtrip)


def frame_marks(db, name, first, length):
    gauge = observation(db, name)
    width = gauge['width']
    count(first, 'initial displayed mark', 0, width - 1)
    count(length, 'ruler length', 1, width)
    marks = []
    for distance in range(length):
        display = (first + distance) % width
        physical = phase_at(display, gauge['origin'], gauge['hand'], width)
        marks.append(dict(detent=display, physical=physical, latch=physical == gauge['physical']))
    return dict(name=name, epoch=gauge['epoch'], marks=marks)


def locate_between(db, name, first, last):
    gauge = observation(db, name)
    before, after = epoch_at(db, name, first), epoch_at(db, name, last)
    width = gauge['width']
    # Compare both frames at the same current physical location.
    physical = gauge['physical']
    a = detent_at(physical, before['origin'], before['hand'], width)
    b = detent_at(physical, after['origin'], after['hand'], width)
    return dict(name=name, same_orientation=before['hand']==after['hand'], start=first, end=last,
                physical=physical, start_detent=a, end_detent=b, clockwise=(b-a)%width)


def verify_encoder(db, name):
    gauge = observation(db, name)
    records = db.execute('SELECT epoch, body FROM index_changes WHERE station=? ORDER BY epoch', (name,)).fetchall()
    faults = []
    for index, entry in enumerate(records):
        saved = json.loads(entry['body'])
        expected = detent_at(saved['physical'], saved['origin'], saved['hand'], gauge['width'])
        if saved['detent'] != expected or saved['epoch'] != entry['epoch'] or entry['epoch'] != index:
            faults.append(entry['epoch'])
    return dict(station=name, known=len(records), epoch=gauge['epoch'], suspect=faults,
                consistent=len(records)==gauge['epoch']+1 and not faults)
