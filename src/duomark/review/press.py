"""Audit actual press traffic against immutable receipts and the measured track."""

from ..db import seal
from ..motor import epoch_at, observation, phase_at
from ..register import history, ticket
from ..sleeve import tape_at


def validate_mark(db, gauge, tape, record):
    issues = []
    raw = {key: value for key, value in record.items() if key != 'receipt'}
    if seal(raw) != record['receipt']:
        issues.append('receipt')
    if tape['stamp'] != record['tape']:
        issues.append('stamp')
    epoch = epoch_at(db, gauge['station'], record['epoch'])
    width = gauge['width']
    physical = phase_at(record['landed_detent'], epoch['origin'], epoch['hand'], width)
    if physical != record['landed_phase']:
        issues.append('landing')
    measured = tape['values'][physical]
    if measured != record['score'] or (measured == tape['top']) != (record['gate'] == 'accepted'):
        issues.append('score')
    if record['travel'] != abs(record['steps']) or record['reversed'] != (record['steps'] * epoch['hand'] < 0):
        issues.append('movement')
    if (record['start_detent'] + record['steps']) % width != record['landed_detent']:
        issues.append('start')
    return issues


def check_press(db, name):
    gauge = observation(db, name)
    tape = tape_at(db, gauge['tape'])
    rows = history(db, name)
    failures = []
    for serial, recorded in enumerate(rows, 1):
        issues = validate_mark(db, gauge, tape, recorded)
        if recorded['serial'] != serial:
            issues.append('serial')
        if issues:
            failures.append(dict(operation=recorded['operation'], fields=issues))
    initial = epoch_at(db, name, 0)['physical']
    expected = rows[-1]['landed_phase'] if rows else initial
    return dict(station=name, tape=tape['stamp'], receipts=len(rows), failures=failures,
                same_latch=expected == gauge['physical'], intact=expected == gauge['physical'] and not failures)


def reconcile(db, name, operation):
    gauge = observation(db, name)
    tape = tape_at(db, gauge['tape'])
    row = ticket(db, name, operation)
    issues = validate_mark(db, gauge, tape, row)
    current_detent = (gauge['hand'] * (row['landed_phase'] - gauge['origin'])) % gauge['width']
    return dict(station=name, operation=operation, issues=issues, archived_epoch=row['epoch'],
                current_epoch=gauge['epoch'], archived_detent=row['landed_detent'], current_detent=current_detent,
                still_on_mark=row['landed_phase'] == gauge['physical'], point=row['landed_phase'], score=row['score'])
