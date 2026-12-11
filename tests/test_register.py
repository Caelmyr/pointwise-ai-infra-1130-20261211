from duomark import motor, register
from duomark.db import Refused
from support import EIGHT, Work, build, start


class TestRegister(Work):
    def setUp(self):
        super().setUp()
        build(self.db, width=8, pieces=[EIGHT])
        start(self.db, physical=2)

    def test_manual_test_policies_take_different_real_motion(self):
        advance = register.align(self.db, 'press', 'forward', 'preload')
        start(self.db, name='other', physical=2)
        short = register.align(self.db, 'other', 'fast', 'shortest')
        self.assertEqual((advance['steps'], advance['landed_phase'], advance['reversed']), (3,5,False))
        self.assertEqual((short['steps'], short['landed_phase'], short['reversed']), (-1,1,True))
        self.assertEqual(register.open_gate(self.db, 'press', 'forward')['physical'], 5)
        self.assertEqual(register.open_gate(self.db, 'other', 'fast')['physical'], 1)

    def test_opposing_policies_can_use_one_shared_best_mark(self):
        start(self.db, name='near', physical=5)
        report = register.align(self.db, 'near', 'same', 'shortest')
        self.assertEqual((report['steps'], report['score'], report['gate']), (0,2,'accepted'))
        self.assertEqual(register.summary(self.db, 'near')['opened'], 1)

    def test_same_work_order_uses_original_receipt_and_does_not_emulate_retry(self):
        first = register.align(self.db, 'press', 'move', 'preload')
        again = register.align(self.db, 'press', 'move', 'preload')
        self.assertEqual(first, again)
        self.assertEqual(register.history(self.db, 'press'), [first])
        with self.assertRaisesRegex(Refused, 'another policy'):
            register.align(self.db, 'press', 'move', 'shortest')
        self.assertTrue(register.proof(self.db, 'press', 'move')['matches'])

    def test_old_gate_ticket_remains_visible_but_historical_after_reindex(self):
        record = register.align(self.db, 'press', 'old', 'preload')
        motor.reindex(self.db, 'press', 3, -1)
        self.assertEqual(register.ticket(self.db, 'press', 'old'), record)
        self.assertEqual(register.align(self.db, 'press', 'old', 'preload'), record)
        before = motor.observation(self.db, 'press')
        with self.assertRaisesRegex(Refused, 'historical'):
            register.open_gate(self.db, 'press', 'old')
        self.assertEqual(motor.observation(self.db, 'press'), before)

    def test_mark_page_and_old_gate_supersession_use_actual_serials(self):
        first = register.align(self.db, 'press', 'x', 'preload')
        second = register.align(self.db, 'press', 'y', 'preload')
        left = register.page(self.db, 'press', limit=1)
        right = register.page(self.db, 'press', first=left['next'], limit=1)
        self.assertEqual((left['readings'],right['readings']), ([first],[second]))
        self.assertIsNone(right['next'])
        with self.assertRaisesRegex(Refused, 'superseded'):
            register.open_gate(self.db, 'press', 'x')
        self.assertEqual(register.open_gate(self.db, 'press', 'y')['receipt'], second['receipt'])

    def test_work_queue_reports_missing_work_separately_from_accepted_marks(self):
        result = register.align(self.db, 'press', 'fact', 'preload')
        queue = register.work_queue(self.db, 'press', ['missing', 'fact'])
        self.assertEqual(queue['records'], [dict(operation='missing', state='missing', receipt=None),
            dict(operation='fact', state='accepted', receipt=result['receipt'], epoch=0)])
        self.assertEqual(register.issue_counts(self.db, 'press')['by_policy'], {'preload':1})

    def test_travel_log_aggregates_relative_motion_and_marks_start(self):
        register.align(self.db, 'press', 'first', 'shortest')
        register.align(self.db, 'press', 'second', 'shortest')
        report = register.travel_log(self.db, 'press', 1, 2)
        self.assertEqual(report['actual_travel'], 1)
        self.assertEqual(report['legs'][0]['from_phase'], 2)
        self.assertTrue(report['legs'][0]['reverse'])
        self.assertEqual(report['legs'][1]['travel'], 0)

    def test_without_commands_gate_is_closed_and_no_receipt_is_invented(self):
        before = motor.observation(self.db, 'press')
        with self.assertRaisesRegex(Refused, 'no record'):
            register.open_gate(self.db, 'press', 'unissued')
        self.assertEqual(register.history(self.db, 'press'), [])
        self.assertEqual(motor.observation(self.db, 'press'), before)

    def test_actual_latch_change_invalidates_ready_gate_without_rewriting_receipt(self):
        first = register.align(self.db, 'press', 'pending', 'preload')
        self.assertEqual(register.open_gate(self.db, 'press', 'pending')['physical'], 5)
        with self.db:
            landed, _ = motor.move(self.db, 'press', 1)
        self.assertEqual(landed, 6)
        with self.assertRaisesRegex(Refused, 'historical'):
            register.open_gate(self.db, 'press', 'pending')
        self.assertEqual(register.ticket(self.db, 'press', 'pending'), first)
