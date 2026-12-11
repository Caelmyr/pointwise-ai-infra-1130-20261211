"""Check approved production positions and compare traffic across mounted presses."""

from ..motor import observation
from ..register import history
from ..sleeve import tape_at
from ..db import Refused


def marked_runs(db, name):
    gauge = observation(db, name)
    tape = tape_at(db, gauge['tape'])
    rows = history(db, name)
    accepted = [row for row in rows if row['gate'] == 'accepted']
    peak_counts = dict.fromkeys(tape['peaks'], 0)
    for row in accepted:
        actual = row['landed_phase']
        peak_counts[actual] = peak_counts.get(actual, 0) + 1
    return dict(station=name, stamp=tape['stamp'], allowed=tape['peaks'], visit_counts=peak_counts,
                blocked=len(rows) - len(accepted), visited=sorted(phase for phase in peak_counts if peak_counts[phase]))


def compare_presses(db, left, right):
    a = observation(db, left)
    b = observation(db, right)
    if a['width'] != b['width']:
        raise Refused('presses must use the same circumference width')
    signatures = [marked_runs(db, press) for press in (left, right)]
    return dict(left=left, right=right, same_tape=a['stamp'] == b['stamp'], same_physical=a['physical'] == b['physical'],
                same_index=a['origin'] == b['origin'] and a['hand'] == b['hand'], marks=signatures)


def compare_expectation(db, name, operation, physical):
    from ..db import count
    from ..register import ticket

    current = observation(db, name)
    track = tape_at(db, current['tape'])
    width = track['width']
    count(physical, 'baseline physical mark', 0, width - 1)
    receipt = ticket(db, name, operation)
    observed = receipt['landed_phase']
    difference = (observed - physical) % width
    intended = track['values'][physical]
    return dict(station=name, receipt=receipt['receipt'], expected=physical, actual=observed,
                same_position=not difference, circular_error=min(difference, width-difference),
                expected_signal=intended, measured=receipt['score'], score_margin=receipt['score']-intended)
