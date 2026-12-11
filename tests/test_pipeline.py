"""End-to-end checks for split scans, real encoder frames and the default promise."""

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from duomark import capture, correlate, drill, motor, register, review, sleeve
from duomark.db import Refused, connect
from duomark.register import job
from support import EIGHT, FOUR, Work, build, start, w

# Template [1, 0, 2, 0] against a scan of [0, 1, 0, 2].
TEMPLATE = FOUR
WHOLE_VALUES = [0, 5, 0, 4]

# The requested split: template slot 0 and scan slot 3 share one piece.
FIRST = [w('master', 0, 1), w('camera', 3, 2)]
SECOND = [w('master', 2, 2), w('camera', 1, 1)]


def pieces(db, name, batches):
    capture.open_ring(db, name, 4)
    for index, batch in enumerate(batches):
        capture.put_piece(db, name, f'piece-{index}', batch)
    return capture.freeze(db, name)


class TestSplitScan(Work):
    def test_whole_and_two_piece_scans_compile_the_same_signed_tape(self):
        whole = build(self.db, 'whole', 4, [TEMPLATE])
        split = build(self.db, 'split', 4, [FIRST, [w('master', 2, 2)], [w('camera', 1, 1)]])
        compiled = correlate.compile_ring(self.db, 'split')
        self.assertEqual(compiled['values'], WHOLE_VALUES)
        self.assertEqual((compiled['top'], compiled['peaks']), (5, [1]))
        self.assertEqual(whole['basis'], split['basis'])
        self.assertEqual(correlate.compare_tracks(self.db, 'whole', 'split')['differences'], [])

    def test_same_ring_name_across_databases_has_one_tape_identity(self):
        build(self.db, 'scan', 4, [TEMPLATE])
        with closing(connect(':memory:')) as other:
            pieces(other, 'scan', [FIRST, [w('master', 2, 2)], [w('camera', 1, 1)]])
            self.assertEqual(sleeve.make_tape(other, 'scan'), sleeve.make_tape(self.db, 'scan'))

    def test_shuffled_resend_and_transport_placeholders_keep_one_tape(self):
        capture.open_ring(self.db, 'retry', 4)
        capture.put_piece(self.db, 'retry', 'b', [None, w('camera', 1, 1)])
        capture.put_piece(self.db, 'retry', 'a', [w('master', 2, 2), None])
        capture.put_piece(self.db, 'retry', 'c', [w('camera', 3, 2), w('master', 0, 1)])
        again = capture.put_piece(self.db, 'retry', 'c', [None, w('master', 0, 1), w('camera', 3, 2)])
        self.assertTrue(again['repeated'])
        capture.freeze(self.db, 'retry')
        track = correlate.compile_ring(self.db, 'retry')
        self.assertEqual((track['values'], track['peaks']), (WHOLE_VALUES, [1]))

    def test_split_piece_rules_still_reject_conflicts_and_keep_real_values(self):
        capture.open_ring(self.db, 'scan', 4)
        with self.assertRaisesRegex(Refused, 'conflicting'):
            capture.put_piece(self.db, 'scan', 'bad', [w('camera', 3, 2), w('camera', 3, 1)])
        capture.put_piece(self.db, 'scan', 'ok', FIRST)
        capture.put_piece(self.db, 'scan', 'more', [SECOND[0]])
        capture.freeze(self.db, 'scan')
        # Template slot 2 has no camera partner; scan slot 3 still pairs with slot 0.
        self.assertEqual(correlate.compile_ring(self.db, 'scan')['values'], [0, 4, 0, 2])

    def test_missing_slots_do_not_leak_between_pieces(self):
        build(self.db, 'zero', 4, [[w('master', 0, 3), w('camera', 1, 0)]])
        track = correlate.compile_ring(self.db, 'zero')
        self.assertEqual(track['values'], [0] * 4)
        self.assertEqual(track['peaks'], [0, 1, 2, 3])


class TestEncoderFrame(Work):
    def test_reversed_encoder_still_lands_paper_on_the_peak(self):
        build(self.db, 'scan', 4, [TEMPLATE])
        start(self.db, 'press', 'tape', 'scan', physical=3, origin=0, hand=-1)
        gauge = motor.observation(self.db, 'press')
        self.assertEqual((gauge['detent'], gauge['physical']), (1, 3))
        receipt = register.align(self.db, 'press', 'order')
        self.assertEqual((receipt['steps'], receipt['travel'], receipt['reversed']), (-2, 2, False))
        self.assertEqual((receipt['landed_detent'], receipt['landed_phase']), (3, 1))
        self.assertEqual(receipt['score'], 5)
        self.assertEqual(register.open_gate(self.db, 'press', 'order')['physical'], 1)
        self.assertTrue(review.check_press(self.db, 'press')['intact'])

    def test_command_sign_is_derived_from_hand_not_assumed_forward(self):
        build(self.db, 'scan', 4, [TEMPLATE])
        start(self.db, 'press', 'tape', 'scan', physical=2, origin=0, hand=-1)
        receipt = register.align(self.db, 'press', 'order')
        # Forward feed is 3 physical slots, so the reversed encoder needs -3.
        self.assertEqual((receipt['steps'], receipt['landed_phase'], receipt['reversed']), (-3, 1, False))
        self.assertEqual(receipt['gate'], 'accepted')

    def test_shortest_policy_may_feed_against_forward_direction(self):
        build(self.db, 'scan', 8, [EIGHT])
        start(self.db, 'press', 'tape', 'scan', physical=2, origin=0, hand=1)
        receipt = register.align(self.db, 'press', 'fast', 'shortest')
        self.assertEqual((receipt['steps'], receipt['landed_phase'], receipt['reversed']), (-1, 1, True))
        self.assertEqual(register.open_gate(self.db, 'press', 'fast')['physical'], 1)


class TestDefaultPromise(Work):
    def test_no_policy_keeps_forward_feed_on_the_eight_slot_tape(self):
        result = drill.default_run(self.db, 'run')
        receipt = result['impression']
        self.assertEqual(result['default'], 'preload')
        self.assertEqual(receipt['policy'], 'preload')
        self.assertEqual(result['peaks'], [1, 5])
        self.assertEqual((receipt['physical_before'], receipt['start_detent']), (2, 2))
        self.assertEqual((receipt['steps'], receipt['travel'], receipt['reversed']), (3, 3, False))
        self.assertEqual((receipt['landed_phase'], receipt['score'], receipt['gate']), (5, 2, 'accepted'))
        self.assertEqual(result['permit']['gate'], 'ready')
        self.assertEqual(result['physical'], 5)

    def test_default_matches_explicit_preload_from_the_same_start(self):
        build(self.db, 'scan', 8, [EIGHT])
        start(self.db, 'press', 'tape', 'scan', physical=2)
        start(self.db, 'other', 'tape', 'scan', physical=2)
        implicit = register.align(self.db, 'press', 'job')
        explicit = register.align(self.db, 'other', 'job', 'preload')
        fields = ('policy', 'physical_before', 'start_detent', 'target_phase', 'steps',
                  'travel', 'reversed', 'landed_phase', 'score', 'gate')
        self.assertEqual({key: implicit[key] for key in fields}, {key: explicit[key] for key in fields})

    def test_zero_step_receipt_when_paper_already_on_a_highest_phase(self):
        build(self.db, 'scan', 8, [EIGHT])
        start(self.db, 'press', 'tape', 'scan', physical=1)
        receipt = register.align(self.db, 'press', 'stamp-check')
        self.assertEqual((receipt['steps'], receipt['travel'], receipt['landed_phase']), (0, 0, 1))
        self.assertEqual(receipt['gate'], 'accepted')
        self.assertEqual(register.open_gate(self.db, 'press', 'stamp-check')['gate'], 'ready')

    def test_equal_distance_tie_resolves_forward_then_lowest_phase(self):
        # Peaks 2 and 4 are both two slots from phase 0 on a six-slot ring.
        build(self.db, 'equidistant', 6,
              [[w('master', 0, 1), w('camera', 2, 1), w('camera', 4, 1)]])
        tape = sleeve.make_tape(self.db, 'equidistant')
        self.assertEqual(tape['peaks'], [2, 4])
        start(self.db, 'press', 'equidistant', 'equidistant', physical=0)
        forward = register.align(self.db, 'press', 'tie')
        self.assertEqual((forward['landed_phase'], forward['steps'], forward['reversed']), (2, 2, False))
        start(self.db, 'short', 'equidistant', 'equidistant', physical=0)
        short = register.align(self.db, 'short', 'tie', 'shortest')
        self.assertEqual((short['landed_phase'], short['steps'], short['reversed']), (2, 2, False))

    def test_unknown_policy_and_retuned_job_are_refused(self):
        build(self.db, 'scan', 8, [EIGHT])
        start(self.db, 'press', 'tape', 'scan', physical=2)
        with self.assertRaisesRegex(Refused, 'unknown movement policy'):
            register.align(self.db, 'press', 'bad', 'legacy')
        first = register.align(self.db, 'press', 'job')
        with self.assertRaisesRegex(Refused, 'another policy'):
            register.align(self.db, 'press', 'job', 'shortest')
        self.assertEqual(register.ticket(self.db, 'press', 'job'), first)


class TestReindexedPress(Work):
    def test_new_order_uses_new_frame_without_moving_paper_or_old_ticket(self):
        result = drill.reindex_pair(self.db, 'pair')
        self.assertTrue(result['same_receipt'])
        self.assertEqual(result['paper'], 5)
        self.assertEqual((result['reindex']['origin'], result['reindex']['hand']), (1, -1))
        self.assertEqual((result['reindex']['detent'], result['reindex']['physical']), (4, 5))
        self.assertEqual(result['fresh']['epoch'], 1)
        self.assertEqual((result['fresh']['landed_phase'], result['fresh']['score']), (5, 2))
        self.assertEqual(result['second_permit']['gate'], 'ready')
        self.assertEqual(result['physical'], 5)
        self.assertEqual(review.reconcile(self.db, 'pair', 'first')['issues'], [])

    def test_old_ticket_does_not_open_gate_after_reindex(self):
        build(self.db, 'scan', 8, [EIGHT])
        start(self.db, 'press', 'tape', 'scan', physical=2)
        record = register.align(self.db, 'press', 'old')
        motor.reindex(self.db, 'press', 1, -1)
        self.assertEqual(register.align(self.db, 'press', 'old'), record)
        with self.assertRaisesRegex(Refused, 'historical'):
            register.open_gate(self.db, 'press', 'old')
        fresh = register.align(self.db, 'press', 'new')
        self.assertEqual(register.open_gate(self.db, 'press', 'new')['receipt'], fresh['receipt'])

    def test_gate_refuses_receipt_mounted_for_a_different_tape(self):
        build(self.db, 'scan', 8, [EIGHT])
        start(self.db, 'press', 'tape', 'scan', physical=2)
        register.align(self.db, 'press', 'job')
        build(self.db, 'other', 8, [[w('master', 0, 1), w('camera', 2, 1)]])
        other = sleeve.make_tape(self.db, 'other')
        sleeve.mount(self.db, 'spare', other)
        with self.db:
            self.db.execute('UPDATE stations SET tape=? WHERE name=?', ('spare', 'press'))
        with self.assertRaisesRegex(Refused, 'another tape'):
            register.open_gate(self.db, 'press', 'job')


class TestCrossProcess(Work):
    def test_split_tape_survives_export_mount_and_reindex_in_real_files(self):
        with TemporaryDirectory() as directory:
            producer, receiver = Path(directory) / 'scan.db', Path(directory) / 'press.db'
            with closing(connect(producer)) as desk:
                pieces(desk, 'scan', [FIRST, [w('master', 2, 2)], [w('camera', 1, 1)]])
                tape = sleeve.make_tape(desk, 'scan')
            with closing(connect(receiver)) as press:
                sleeve.mount(press, 'field', tape)
                motor.boot(press, 'unit', 'field', 2, 0, 1)
                first = register.align(press, 'unit', 'old')
                motor.reindex(press, 'unit', 1, -1)
                retry = register.align(press, 'unit', 'old')
                self.assertEqual(retry, first)
                fresh = register.align(press, 'unit', 'new')
                permit = register.open_gate(press, 'unit', 'new')
            with closing(connect(receiver)) as later:
                self.assertEqual(sleeve.tape_at(later, 'field'), tape)
                self.assertEqual(register.ticket(later, 'unit', 'old'), first)
                self.assertEqual(first['landed_phase'], 1)
                self.assertEqual(fresh['steps'], 0)
                self.assertEqual(motor.observation(later, 'unit')['physical'], 1)
                self.assertEqual(permit['physical'], 1)
                self.assertTrue(review.check_press(later, 'unit')['intact'])


class TestDefaultPolicyContract(Work):
    def test_default_constant_matches_no_policy_behavior(self):
        self.assertEqual(job.DEFAULT_POLICY, 'preload')
        self.assertNotIn('legacy', job.POLICIES)
