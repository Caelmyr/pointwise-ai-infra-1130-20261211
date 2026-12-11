"""Shift handover summaries combine actual movement with encoder changes."""

from ..db import count
from ..motor import epochs, observation
from ..register import history
from ..sleeve import verify_local


def shift(db, name, first=0, through=None):
    gauge = observation(db, name)
    count(first, 'first epoch', 0, gauge['epoch'])
    if through is None:
        through = gauge['epoch']
    count(through, 'last epoch', first, gauge['epoch'])
    data = history(db, name)
    frames = {}
    for mark in data:
        if not first <= mark['epoch'] <= through:
            continue
        info = frames.setdefault(mark['epoch'], dict(moves=0, travel=0, reverse=0, good=0))
        info['moves'] += 1
        info['travel'] += mark['travel']
        info['reverse'] += mark['reversed']
        info['good'] += mark['gate'] == 'accepted'
    records = []
    start = first - 1
    while start is not None and start < through:
        interval = epochs(db, name, after=start, limit=min(100, through-start))
        for frame in interval['frames']:
            movement = frames.get(frame['epoch'], dict(moves=0, travel=0, reverse=0, good=0))
            records.append(dict(movement, epoch=frame['epoch'], origin=frame['origin'], hand=frame['hand'],
                                initial_phase=frame['physical']))
        if len(interval['frames']) == 0:
            break
        start = interval['frames'][-1]['epoch']
    return dict(name=name, first=first, through=through, current_physical=gauge['physical'], frames=records)


def dispatch_check(db, name, approved):
    gauge = observation(db, name)
    comparison = verify_local(db, gauge['tape'], approved)
    return dict(station=name, mounted=gauge['tape'], press_epoch=gauge['epoch'], within_dispatch=comparison['matches'],
                frame_width=gauge['width'], observed=comparison['stamp'], approved=approved)


def movement_spread(db, name):
    gauge = observation(db, name)
    rows = history(db, name)
    width = gauge['width']
    position_counts = [0] * width
    zeros = []
    for row in rows:
        position_counts[row['landed_phase']] += 1
        if row['steps'] == 0:
            zeros.append(row['serial'])
    populated = [dict(phase=index, uses=value) for index, value in enumerate(position_counts) if value]
    return dict(name=name, distinct=len(populated), actual_phases=populated, assessments=len(rows), zero_step=zeros)
