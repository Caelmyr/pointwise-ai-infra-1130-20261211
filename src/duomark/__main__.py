"""Scanner and press workbench commands."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

from . import capture, correlate, drill, motor, register, review, sleeve
from .db import Refused, connect, packed
from .register import job


def commands():
    return {
        'new': (capture.open_ring, 'name width:i'), 'feed': (capture.put_piece, 'name part samples:j'),
        'seal': (capture.freeze, 'name'), 'compile': (correlate.compile_ring, 'name'), 'export': (sleeve.make_tape, 'name'),
        'mount': (sleeve.mount, 'name tape:j'), 'tape': (sleeve.tape_at, 'name'), 'density': (sleeve.density, 'name phase:i'),
        'start': (motor.boot, 'name mounted physical:i origin:i hand:i'), 'station': (motor.observation, 'name'),
        'reindex': (motor.reindex, 'name origin:i hand:i'), 'align': (job.align, 'name operation policy:?'),
        'history': (job.history, 'name'), 'ticket': (register.ticket, 'name operation'),
        'gate': (register.open_gate, 'name operation'), 'ledger': (register.summary, 'name'),
        'coverage': (capture.coverage, 'name'), 'window': (capture.window, 'name side start:i length:i'),
        'piece': (capture.intake_receipt, 'name part'), 'verify-scans': (capture.verify, 'name'),
        'lag-rank': (correlate.rank_lags, 'name limit:i'), 'lag-inputs': (correlate.overlap, 'name phase:i'),
        'shape': (correlate.contours, 'name tolerance:i'), 'levels': (correlate.scanner_levels, 'name'),
        'contrast': (correlate.compare_tracks, 'first second'),
        'strip': (sleeve.strip, 'name phase:i length:i'), 'archive': (sleeve.manifest, ''),
        'plateau': (sleeve.plateau, 'name phase:i tolerance:i'),
        'index-history': (motor.epochs, 'name'), 'wheel': (motor.wheel, 'name'),
        'translate': (motor.translate, 'name old:i detent:i'),
        'check-press': (review.check_press, 'name'), 'reconcile': (review.reconcile, 'name operation'),
        'shift': (review.shift, 'name'), 'accumulate': (review.movement_spread, 'name'),
        'dispatch-check': (review.dispatch_check, 'name approved'),
        'demo': (drill.demo, 'name'), 'reindex-drill': (drill.reindex_drill, 'name'),
        'fanout': (drill.fanout, 'name seed:i width:i'), 'bench': (drill.benchmark, 'rounds:i'),
        'all-pieces': (capture.receipts, 'name'), 'compare-scans': (capture.revision_difference, 'left right'),
        'peak-margin': (correlate.peak_margin, 'name'), 'lag-inverses': (correlate.reverse_pair_diagnostic, 'name'),
        'first-crossing': (sleeve.crossing, 'name start:i direction:i minimum:i'), 'press-users': (sleeve.station_users, 'name'),
        'verify-encoder': (motor.verify_encoder, 'name'), 'issue-counts': (register.issue_counts, 'name'),
        'archive-peaks': (sleeve.reread, 'name'), 'frame-transitions': (motor.frame_transitions, 'name'), 'check-frame': (motor.check_frame, 'name physical:i'),
        'frame-marks': (motor.frame_marks, 'name first:i length:i'), 'frame-difference': (motor.locate_between, 'name first:i last:i'),
        'travel-log': (register.travel_log, 'name first:i through:i'), 'queue': (register.work_queue, 'name operations:j'),
        'compare-mark': (review.compare_expectation, 'name operation physical:i'),
        'pair-drill': (drill.station_pair, 'name'), 'index-runbook': (drill.exercise_frames, 'name changes:j'),
        'default-drill': (drill.default_run, 'name'), 'reindex-pair': (drill.reindex_pair, 'name'),
    }


def document(value):
    if value == '-':
        return json.load(sys.stdin)
    if value.startswith('@'):
        return json.loads(Path(value[1:]).read_text(encoding='utf-8-sig'))
    return json.loads(value)


def main(argv=None):
    routes = commands()
    parser = argparse.ArgumentParser(prog='duomark')
    parser.add_argument('--db', default='workbench.sqlite3')
    menus = parser.add_subparsers(required=True, dest='action')
    for name, (_, fields) in routes.items():
        sub = menus.add_parser(name)
        for token in fields.split():
            key, _, kind = token.partition(':')
            if kind == '?':
                sub.add_argument(key, nargs='?')
            else:
                sub.add_argument(key, type={'': str, 'i': int, 'j': document}[kind])
    listener = menus.add_parser('serve')
    listener.add_argument('--host', default='0.0.0.0')
    listener.add_argument('--port', default=8080, type=int)
    try:
        opts = vars(parser.parse_args(argv))
        filename = opts.pop('db')
        action = opts.pop('action')
        if action == 'serve':
            from .http import serve

            serve(filename, **opts)
            return 0
        with closing(connect(filename)) as db:
            result = routes[action][0](db, **{key: value for key, value in opts.items() if value is not None})
    except (Refused, OSError, sqlite3.Error, ValueError) as exc:
        print(packed({'error': str(exc)}), file=sys.stderr)
        return 2
    print(packed(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
