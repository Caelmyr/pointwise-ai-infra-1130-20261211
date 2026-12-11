"""Press receipts are queried by their original issue ID or contiguous serial interval."""

import json
from ..db import Refused, count, find, identity, seal
from ..motor import observation
from .job import history


def ticket(db, name, operation):
    observation(db, name)
    identity(operation, 'operation')
    row = find(db, 'SELECT body FROM impressions WHERE station=? AND operation=?', name, operation)
    return json.loads(row['body'])


def page(db, name, first=1, limit=20):
    gauge = observation(db, name)
    count(first, 'starting serial', 1, 10_000_000)
    count(limit, 'page size', 1, 100)
    rows = db.execute('SELECT body, serial FROM impressions WHERE station=? AND serial>=? ORDER BY serial LIMIT ?',
                      (name, first, limit + 1)).fetchall()
    return dict(name=name, first=first, current_epoch=gauge['epoch'], readings=[json.loads(row['body']) for row in rows[:limit]],
                next=rows[limit]['serial'] if len(rows) > limit else None)


def summary(db, name, epoch=None):
    gauge = observation(db, name)
    if epoch is not None:
        count(epoch, 'epoch', 0, gauge['epoch'])
    rows = history(db, name)
    if epoch is not None:
        rows = [row for row in rows if row['epoch'] == epoch]
    return dict(name=name, epoch=epoch, issued=len(rows), opened=sum(row['gate'] == 'accepted' for row in rows),
                reversed=sum(row['reversed'] for row in rows), travel=sum(row['travel'] for row in rows),
                current=gauge['physical'], last=rows[-1]['receipt'] if rows else None)


def proof(db, name, operation):
    row = ticket(db, name, operation)
    expected = seal({key: value for key, value in row.items() if key != 'receipt'})
    return dict(station=name, operation=operation, matches=expected == row['receipt'],
                stored=row['receipt'], computed=expected, epoch=row['epoch'])


def open_gate(db, name, operation):
    gauge = observation(db, name)
    row = ticket(db, name, operation)
    if row['gate'] != 'accepted':
        raise Refused('impression blocked by the measured mark')
    if row['tape'] != gauge['stamp']:
        raise Refused('stored receipt belongs to another tape')
    if row['epoch'] != gauge['epoch'] or row['landed_phase'] != gauge['physical']:
        raise Refused('stored receipt is historical; take a current impression before opening the gate')
    current = db.execute('SELECT MAX(serial) FROM impressions WHERE station=?', (name,)).fetchone()[0]
    if current != row['serial']:
        raise Refused('stored receipt has been superseded by another impression')
    return dict(station=name, current=True, gate='ready', receipt=row['receipt'], stamp=row['tape'],
                physical=row['landed_phase'], confirmed_score=row['score'])


def travel_log(db, name, first, through):
    observation(db, name)
    count(first, 'initial serial', 1, 10_000_000)
    count(through, 'last serial', first, 10_000_000)
    records = db.execute('SELECT body FROM impressions WHERE station=? AND serial BETWEEN ? AND ? ORDER BY serial',
                         (name, first, through)).fetchall()
    rows = [json.loads(record['body']) for record in records]
    legs = []
    for mark in rows:
        legs.append(dict(serial=mark['serial'], epoch=mark['epoch'], travel=mark['travel'],
                         from_phase=mark['physical_before'], actual_phase=mark['landed_phase'],
                         accepted=mark['gate']=='accepted', reverse=mark['reversed']))
    return dict(name=name, first=first, through=through, count=len(rows),
                actual_travel=sum(leg['travel'] for leg in legs), legs=legs)


def work_queue(db, name, operations):
    observation(db, name)
    if not isinstance(operations, list) or len(operations) > 100:
        raise Refused('expect a list of up to 100 operation identifiers')
    result = []
    for requested in operations:
        operation = identity(requested, 'operation')
        found = db.execute('SELECT body FROM impressions WHERE station=? AND operation=?', (name, operation)).fetchone()
        if found is None:
            result.append(dict(operation=operation, state='missing', receipt=None))
        else:
            existing = json.loads(found['body'])
            result.append(dict(operation=operation, state=existing['gate'], receipt=existing['receipt'], epoch=existing['epoch']))
    return dict(name=name, records=result)


def issue_counts(db, name):
    gauge = observation(db, name)
    rows = db.execute('SELECT policy, COUNT(*) AS quantity FROM impressions WHERE station=? GROUP BY policy',
                      (name,)).fetchall()
    totals = {row['policy']: row['quantity'] for row in rows}
    return dict(station=name, attempts=sum(totals.values()), by_policy=totals, current_epoch=gauge['epoch'])
