
from duomark import motor, register, review
from duomark.db import packed
from support import EIGHT, Work, build, start


class TestReview(Work):
    def setUp(self):
        super().setUp()
        build(self.db, width=8, pieces=[EIGHT])
        self.install = start(self.db, physical=2)

    def test_empty_press_audit_uses_installed_baseline(self):
        report = review.check_press(self.db, 'press')
        self.assertEqual(report['receipts'], 0)
        self.assertTrue(report['intact'])
        self.assertEqual(report['tape'], self.install['stamp'])

    def test_archive_reconciliation_translates_old_position_without_movement(self):
        receipt = register.align(self.db, 'press', 'first', 'preload')
        motor.reindex(self.db, 'press', 1, -1)
        view = review.reconcile(self.db, 'press', 'first')
        self.assertEqual((view['archived_detent'],view['current_detent'],view['point']), (5,4,5))
        self.assertEqual(view['issues'], [])
        self.assertTrue(view['still_on_mark'])
        self.assertEqual(register.ticket(self.db, 'press', 'first'), receipt)

    def test_changing_receipt_content_is_observable_separately_from_gate(self):
        original = register.align(self.db, 'press', 'initial', 'preload')
        with self.db:
            bad = dict(original, score=99)
            self.db.execute('UPDATE impressions SET body=? WHERE station=?', (packed(bad),'press'))
        report = review.check_press(self.db, 'press')
        self.assertFalse(report['intact'])
        self.assertTrue(report['same_latch'])
        self.assertEqual(report['failures'], [dict(operation='initial', fields=['receipt','score'])])

    def test_two_press_visits_keep_their_own_peak_marks(self):
        register.align(self.db, 'press', 'first', 'preload')
        start(self.db, name='other', physical=2)
        register.align(self.db, 'other', 'first', 'shortest')
        report = review.compare_presses(self.db, 'press', 'other')
        self.assertTrue(report['same_tape'])
        self.assertTrue(report['same_index'])
        self.assertFalse(report['same_physical'])
        self.assertEqual([row['visited'] for row in report['marks']], [[5],[1]])

    def test_shift_interval_retains_frame_without_new_commands(self):
        register.align(self.db, 'press', 'first', 'preload')
        motor.reindex(self.db, 'press', 1, -1)
        motor.reindex(self.db, 'press', 2, -1)
        report = review.shift(self.db, 'press', through=1)
        self.assertEqual([row['epoch'] for row in report['frames']], [0,1])
        self.assertEqual([row['moves'] for row in report['frames']], [1,0])
        self.assertEqual([row['travel'] for row in report['frames']], [3,0])
        self.assertEqual(report['current_physical'], 5)

    def test_dispatch_proof_and_measured_margin_are_separate(self):
        register.align(self.db, 'press', 'short', 'shortest')
        probe = review.compare_expectation(self.db, 'press', 'short', 5)
        self.assertEqual((probe['actual'],probe['circular_error'],probe['score_margin']), (1,4,0))
        self.assertFalse(probe['same_position'])
        self.assertTrue(review.dispatch_check(self.db, 'press', self.install['stamp'])['within_dispatch'])
        self.assertFalse(review.dispatch_check(self.db, 'press', 'b'*64)['within_dispatch'])

    def test_movement_spread_counts_zero_step_by_receipt(self):
        first = register.align(self.db, 'press', 'fast', 'shortest')
        again = register.align(self.db, 'press', 'already', 'shortest')
        register.align(self.db, 'press', 'already', 'shortest')
        result = review.movement_spread(self.db, 'press')
        self.assertEqual(result['assessments'], 2)
        self.assertEqual(result['zero_step'], [again['serial']])
        self.assertEqual(result['actual_phases'], [dict(phase=first['landed_phase'], uses=2)])
