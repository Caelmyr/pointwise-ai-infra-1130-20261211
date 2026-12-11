"""Run ordinary scanner-to-press jobs with an independent local install."""

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from .. import capture, motor, register, review, sleeve
from ..db import Refused, connect


def sample(side, slot, amplitude):
    return dict(side=side, slot=slot, amplitude=amplitude)


def scan(db, name, width, batches):
    capture.open_ring(db, name, width)
    receipts = []
    for index, piece in enumerate(batches):
        receipts.append(capture.put_piece(db, name, f'exercise-{index}', piece))
    calibration = capture.freeze(db, name)
    return dict(calibration=calibration, receipts=receipts, tape=sleeve.make_tape(db, name))


def demo(db, name):
    bins = [sample('master', 0, 1), sample('master', 2, 2),
            sample('camera', 1, 1), sample('camera', 3, 2)]
    scans = scan(db, name, 4, [bins])
    tape = scans['tape']
    with TemporaryDirectory(prefix='duomark-press-') as location:
        desk_path = Path(location) / 'press.db'
        with closing(connect(desk_path)) as desk:
            mounted = sleeve.mount(desk, name, tape)
            motor.boot(desk, name, name, 0, 0, 1)
            impression = register.align(desk, name, 'demo')
            permit = register.open_gate(desk, name, 'demo')
        with closing(connect(desk_path)) as later:
            reread = register.ticket(later, name, 'demo')
            audit = review.check_press(later, name)
    return dict(mounted=mounted, calibration=scans['calibration'], impression=impression, permit=permit,
                persisted=reread == impression, intact=audit['intact'])


def reindex_drill(db, name):
    bins = [sample('master', 0, 3), sample('camera', 0, 2), sample('master', 3, -1)]
    tape = scan(db, name, 5, [bins])['tape']
    sleeve.mount(db, name, tape)
    motor.boot(db, name, name, 0, 0, 1)
    before = register.align(db, name, 'before')
    moved = motor.reindex(db, name, 2, -1)
    original = register.ticket(db, name, 'before')
    again = register.align(db, name, 'before')
    return dict(first=before, after=moved, archived=original, retry_same=again==before, review=review.reconcile(db, name, 'before'))


def exercise_frames(db, name, changes):
    from ..db import Refused

    if not isinstance(changes, list) or len(changes) > 20:
        raise Refused('frame exercise needs a list of up to 20 checkpoints')
    initial = motor.observation(db, name)
    steps = []
    for item in changes:
        if not isinstance(item, dict) or item.keys() != {'origin', 'hand'}:
            raise Refused('each frame must provide origin and hand')
    for item in changes:
        frame = motor.reindex(db, name, item['origin'], item['hand'])
        steps.append(dict(epoch=frame['epoch'], detent=frame['detent'], physical=frame['physical']))
    current = motor.observation(db, name)
    return dict(name=name, start_epoch=initial['epoch'], after_epoch=current['epoch'], moves=steps,
                same_physical=initial['physical'] == current['physical'])


def station_pair(db, name):
    rows = [sample('master', 0, 1), sample('master', 4, 1), sample('camera', 1, 1), sample('camera', 5, 1)]
    tape = scan(db, name, 8, [rows])['tape']
    checks = {}
    with TemporaryDirectory(prefix='duomark-pair-') as location:
        for policy in ('preload', 'shortest'):
            deskfile = Path(location) / f'{policy}.db'
            with closing(connect(deskfile)) as target:
                mounted = sleeve.mount(target, 'shared', tape)
                motor.boot(target, 'stage', 'shared', 2, 0, 1)
                result = register.align(target, 'stage', policy, policy)
            with closing(connect(deskfile)) as later:
                checks[policy] = dict(mounted=mounted['stamp'], actual=result,
                                      gate=register.open_gate(later, 'stage', policy),
                                      intact=review.check_press(later, 'stage')['intact'])
    return dict(tape=tape['stamp'], peaks=tape['peaks'], checks=checks)


def default_run(db, name):
    """Exercise the no-policy promise on the eight-slot two-peak tape."""
    rows = [sample('master', 0, 1), sample('master', 4, 1), sample('camera', 1, 1), sample('camera', 5, 1)]
    tape = scan(db, name, 8, [rows])['tape']
    sleeve.mount(db, name, tape)
    motor.boot(db, name, name, 2, 0, 1)
    result = register.align(db, name, 'trial')
    holds = motor.observation(db, name)
    permit = register.open_gate(db, name, 'trial')
    return dict(tape=tape['stamp'], peaks=tape['peaks'], impression=result, permit=permit,
                physical=holds['physical'], default=result['policy'])


def reindex_pair(db, name):
    """Keep the paper still, change the encoder, then align a fresh order."""
    rows = [sample('master', 0, 1), sample('master', 4, 1), sample('camera', 1, 1), sample('camera', 5, 1)]
    tape = scan(db, name, 8, [rows])['tape']
    sleeve.mount(db, name, tape)
    motor.boot(db, name, name, 2, 0, 1)
    first = register.align(db, name, 'first')
    first_permit = register.open_gate(db, name, 'first')
    paper = motor.observation(db, name)['physical']
    changed = motor.reindex(db, name, 1, -1)
    retried = register.ticket(db, name, 'first')
    retried_again = register.align(db, name, 'first')
    stale = None
    try:
        register.open_gate(db, name, 'first')
    except Refused as exc:
        stale = str(exc)
    fresh = register.align(db, name, 'second')
    second_permit = register.open_gate(db, name, 'second')
    return dict(tape=tape['stamp'], peaks=tape['peaks'], first=first, first_permit=first_permit,
                paper=paper, reindex=changed, retried=retried, same_receipt=retried == first,
                retried_again=retried_again == first, stale_gate=stale,
                fresh=fresh, second_permit=second_permit,
                physical=motor.observation(db, name)['physical'])
