from random import Random

from duomark import capture, drill, motor
from duomark.db import Refused
from duomark.drill.bench import chop, generated
from support import Work, build, start


class TestDrill(Work):
    def test_demo_runs_through_detached_press_and_rereads_receipt(self):
        output = drill.demo(self.db, 'classroom')
        self.assertTrue(output['persisted'])
        self.assertTrue(output['intact'])
        self.assertEqual(output['permit']['physical'], 1)
        self.assertEqual(output['impression']['score'], 5)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM stations').fetchone()[0], 0)

    def test_seed_reproduces_scans_and_nontrivial_order(self):
        initial = generated(20, 5)
        second = generated(20, 5)
        self.assertEqual(initial, second)
        self.assertNotEqual(initial, generated(20,6))
        self.assertEqual(chop(initial, Random(44)), chop(second, Random(44)))
        self.assertEqual({sample['side'] for sample in initial}, {'master','camera'})

    def test_chopper_covers_every_observed_slot_and_short_tail(self):
        initial = generated(17, 42)
        pieces = chop(initial, Random(9))
        read = [tuple(sorted(row.items())) for part in pieces[:-1] for row in part]
        self.assertCountEqual(read, [tuple(sorted(row.items())) for row in initial])
        self.assertEqual(pieces[-1], [None,pieces[-2][-1]])

    def test_fanout_proves_same_canonical_input_across_shuffle(self):
        output = drill.fanout(self.db, 'ribbon', 7, 19)
        self.assertTrue(output['same_basis'])
        self.assertGreater(output['observations'], 20)
        self.assertGreater(output['pieces'], 1)
        self.assertEqual(output['observations'], capture.verify(self.db, 'ribbon')['size'])

    def test_bench_checks_measured_time_across_two_real_press_sizes(self):
        checks = drill.benchmark(self.db, 2)['samples']
        self.assertEqual([row['width'] for row in checks], [24,72])
        self.assertLess(checks[0]['maximum_bytes'], checks[1]['maximum_bytes'])
        for row in checks:
            self.assertGreater(row['median_ns'], 0)
            self.assertGreaterEqual(row['largest_ns'], row['median_ns'])

    def test_reindex_drill_has_readonly_retry_after_encoder_update(self):
        result = drill.reindex_drill(self.db, 'press-check')
        self.assertTrue(result['retry_same'])
        self.assertEqual(result['after']['epoch'], 1)
        self.assertEqual(result['after']['physical'], result['first']['landed_phase'])
        self.assertEqual(result['archived'], result['first'])
        self.assertEqual(result['review']['issues'], [])

    def test_two_test_policies_commit_own_archived_actual_path(self):
        result = drill.station_pair(self.db, 'choice')
        marks = result['checks']
        a, b = marks['preload'], marks['shortest']
        self.assertEqual(a['mounted'], b['mounted'])
        self.assertEqual((a['gate']['physical'], b['gate']['physical']), (5,1))
        self.assertEqual((a['actual']['travel'], b['actual']['travel']), (3,1))
        self.assertTrue(a['intact'] and b['intact'])

    def test_frame_runbook_changes_index_without_moving_sleeve(self):
        build(self.db)
        start(self.db, physical=2)
        run = drill.exercise_frames(self.db, 'press', [dict(origin=1, hand=-1), dict(origin=2, hand=1)])
        self.assertEqual(run['start_epoch'], 0)
        self.assertEqual(run['after_epoch'], 2)
        self.assertEqual([f['detent'] for f in run['moves']], [3,0])
        self.assertEqual(motor.observation(self.db, 'press')['physical'], 2)
        with self.assertRaisesRegex(Refused, 'origin and hand'):
            drill.exercise_frames(self.db, 'press', [dict(origin=0, hand=1), dict(origin=2)])
        self.assertEqual(motor.observation(self.db, 'press')['epoch'], 2)
