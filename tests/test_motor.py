from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from duomark import motor, register
from duomark.db import Refused, connect
from support import EIGHT, Work, build, start


class TestMotor(Work):
    def boot(self, **kwargs):
        build(self.db, width=8, pieces=[EIGHT])
        return start(self.db, **kwargs)

    def test_forward_and_reflected_frames_are_true_inverses(self):
        for width in (4, 7, 8):
            for hand in (-1,1):
                with self.subTest(width=width, hand=hand):
                    done = [motor.phase_at(motor.detent_at(point, 3, hand, width), 3, hand, width)
                            for point in range(width)]
                    self.assertEqual(done, list(range(width)))

    def test_reindex_retains_physical_latch_and_changes_display(self):
        before = self.boot(physical=6)
        new = motor.reindex(self.db, 'press', 3, -1)
        check = motor.check_frame(self.db, 'press', 6)
        self.assertEqual((before['physical'], new['physical'], new['detent']), (6,6,5))
        self.assertEqual((check['physical'], check['detent'], check['at_latch']), (6,5,True))
        self.assertEqual(motor.epoch_at(self.db, 'press', 0), before)
        self.assertTrue(motor.verify_encoder(self.db, 'press')['consistent'])

    def test_relative_motor_move_uses_current_physical_latch_even_after_reindex(self):
        self.boot(physical=4)
        motor.reindex(self.db, 'press', 1, -1)
        with self.db:
            landed = motor.move(self.db, 'press', 2)
        self.assertEqual(landed, (2,7))
        self.assertEqual(motor.observation(self.db, 'press')['physical'], 2)

    def test_atomic_reindex_refuses_non_integer_frame_without_new_epoch(self):
        self.boot(physical=7, origin=3, hand=-1)
        for origin, hand in [(8,1), (0,0), (0,True)]:
            with self.subTest(origin=origin, hand=hand), self.assertRaises(Refused):
                motor.reindex(self.db, 'press', origin, hand)
        self.assertEqual(motor.observation(self.db, 'press')['epoch'], 0)
        self.assertEqual(motor.epochs(self.db, 'press')['frames'][0]['physical'], 7)

    def test_display_marks_wrap_without_rotating_latch(self):
        self.boot(physical=4, origin=1, hand=-1)
        view = motor.frame_marks(self.db, 'press', 7, 3)
        self.assertEqual([row['physical'] for row in view['marks']], [2,1,0])
        self.assertEqual([row['detent'] for row in view['marks']], [7,0,1])
        latch = [row for row in motor.wheel(self.db, 'press')['positions'] if row['at_latch']]
        self.assertEqual(latch, [dict(detent=5, physical=4, at_latch=True)])

    def test_frame_history_pages_and_relative_translation(self):
        self.boot(physical=6)
        first = motor.reindex(self.db, 'press', 3, -1)
        second = motor.reindex(self.db, 'press', 2, -1)
        early = motor.epochs(self.db, 'press', limit=2)
        late = motor.epochs(self.db, 'press', after=early['after'], limit=2)
        self.assertEqual(late['frames'], [second])
        self.assertEqual(early['frames'][1], first)
        read = motor.translate(self.db, 'press', 0, 6)
        self.assertEqual((read['physical'], read['previous'], read['current']), (6,6,4))
        self.assertEqual(motor.locate_between(self.db, 'press', 0, 2)['clockwise'], 6)

    def test_frame_cross_process_persists_distinct_latch_and_index(self):
        with TemporaryDirectory() as temporary:
            filename = Path(temporary) / 'press.db'
            with closing(connect(filename)) as db:
                build(db, width=8, pieces=[EIGHT])
                start(db, physical=2)
                old = register.align(db, 'press', 'observed', 'preload')
                expected = motor.reindex(db, 'press', 1, -1)
            with closing(connect(filename)) as db:
                self.assertEqual(motor.observation(db, 'press'), expected)
                self.assertEqual(register.ticket(db, 'press', 'observed'), old)
                self.assertEqual(motor.frame_transitions(db, 'press')['transitions'][0]['physical'], 5)

    def test_failed_motion_transaction_does_not_leave_changed_physical_head(self):
        self.boot(physical=4, origin=3, hand=-1)
        initial = motor.observation(self.db, 'press')
        with self.assertRaisesRegex(RuntimeError, 'operator withdrew test'):
            with self.db:
                actual = motor.move(self.db, 'press', -2)
                self.assertNotEqual(actual[0], initial['physical'])
                raise RuntimeError('operator withdrew test')
        self.assertEqual(motor.observation(self.db, 'press'), initial)
        self.assertTrue(motor.verify_encoder(self.db, 'press')['consistent'])
