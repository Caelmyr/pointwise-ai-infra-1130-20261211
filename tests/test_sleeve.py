from contextlib import closing
from copy import deepcopy

from duomark import sleeve
from duomark.db import Refused, connect, seal
from support import FOUR, Work, build, start


class TestSleeve(Work):
    def setUp(self):
        super().setUp()
        build(self.db)
        self.tape = sleeve.make_tape(self.db, 'scan')

    def test_mount_into_press_that_has_no_scanner_source(self):
        with closing(connect(':memory:')) as receiver:
            mount = sleeve.mount(receiver, 'local', self.tape)
            self.assertEqual(mount['stamp'], self.tape['stamp'])
            self.assertEqual(sleeve.tape_at(receiver, 'local'), self.tape)
            self.assertEqual(receiver.execute('SELECT COUNT(*) FROM rings').fetchone()[0], 0)
            self.assertEqual(sleeve.density(receiver, 'local', 1)['signal'], 5)

    def test_mount_rejects_changed_track_and_resealed_wrong_peaks(self):
        fields = deepcopy(self.tape)
        fields['values'][0] = 3
        with self.assertRaisesRegex(Refused, 'stamp'):
            sleeve.mount(self.db, 'bad', fields)
        fields['peaks'] = [0]
        fields['stamp'] = seal({key: value for key, value in fields.items() if key != 'stamp'})
        with self.assertRaisesRegex(Refused, 'peak index'):
            sleeve.mount(self.db, 'bad', fields)
        self.assertEqual(sleeve.manifest(self.db)['archives'], [])

    def test_alias_reinstall_does_not_replace_tape(self):
        first = sleeve.mount(self.db, 'assigned', self.tape)
        self.assertEqual(sleeve.mount(self.db, 'assigned', self.tape), first)
        build(self.db, 'different', pieces=[FOUR[:3]])
        second = sleeve.make_tape(self.db, 'different')
        with self.assertRaisesRegex(Refused, 'another track'):
            sleeve.mount(self.db, 'assigned', second)
        self.assertEqual(sleeve.tape_at(self.db, 'assigned'), self.tape)

    def test_read_strip_covers_wrapped_endpoint_and_retains_peak_indicators(self):
        sleeve.mount(self.db, 'assigned', self.tape)
        positions = sleeve.strip(self.db, 'assigned', 3, 3)['positions']
        self.assertEqual([row['phase'] for row in positions], [3, 0, 1])
        self.assertEqual([row['peak'] for row in positions], [False, False, True])
        self.assertEqual(sleeve.reread(self.db, 'assigned')['top'], 5)
        with self.assertRaisesRegex(Refused, 'strip size'):
            sleeve.strip(self.db, 'assigned', 3, 5)

    def test_manifest_walk_is_stable_even_for_one_artifact_with_aliases(self):
        for alias in ['zeta', 'before', 'alpha']:
            sleeve.mount(self.db, alias, self.tape)
        first = sleeve.manifest(self.db, limit=2)
        tail = sleeve.manifest(self.db, after=first['after'])
        self.assertEqual([item['name'] for item in first['archives']], ['alpha', 'before'])
        self.assertEqual([item['name'] for item in tail['archives']], ['zeta'])
        self.assertIsNone(tail['after'])

    def test_exact_threshold_respects_direction_and_includes_current_mark(self):
        sleeve.mount(self.db, 'probe', self.tape)
        self.assertEqual(sleeve.crossing(self.db, 'probe', 0, 1, 4)['phase'], 1)
        self.assertEqual(sleeve.crossing(self.db, 'probe', 0, -1, 4)['phase'], 3)
        self.assertEqual(sleeve.crossing(self.db, 'probe', 1, -1, 5)['travel'], 0)
        self.assertFalse(sleeve.crossing(self.db, 'probe', 1, -1, 6)['found'])

    def test_counterpart_has_bounded_rotational_distance(self):
        sleeve.mount(self.db, 'probe', self.tape)
        near = sleeve.plateau(self.db, 'probe', 3, 1)
        self.assertEqual(near['matches'], [dict(phase=1, signal=5, forward=2, backward=2),
                                          dict(phase=3, signal=4, forward=0, backward=0)])
        self.assertEqual(sleeve.phase_histogram(self.db, 'probe')['bands'][-1]['phases'], [0, 2])

    def test_inspection_lists_actual_station_with_trusted_archive(self):
        start(self.db, physical=1)
        matches = sleeve.verify_local(self.db, 'tape', self.tape['stamp'])
        self.assertTrue(matches['matches'])
        self.assertEqual(matches['mounted_stations'], 1)
        self.assertTrue(sleeve.station_users(self.db, 'tape')['users'][0]['at_peak'])
        self.assertFalse(sleeve.verify_local(self.db, 'tape', '0'*64)['matches'])
