from duomark import correlate
from duomark.db import Refused
from support import FOUR, Work, build, w


class TestCorrelation(Work):
    def test_complete_signed_physical_circumference(self):
        rows = [w('master', 4, -3), w('master', 1, 2), w('camera', 0, 7), w('camera', 2, -1)]
        build(self.db, width=5, pieces=[rows])
        compiled = correlate.compile_ring(self.db, 'scan')
        self.assertEqual(compiled['values'], [0, -23, 0, 3, 14])
        self.assertEqual((compiled['top'], compiled['peaks']), (14, [4]))

    def test_ragged_tail_bridge_yields_distinct_phases(self):
        rows = [w('master', 0, 2), w('camera', 1, 7), w('camera', 4, -1)]
        build(self.db, 'wide', 5, [rows])
        build(self.db, 'ragged', 5, [rows+[None], [rows[-1]], []])
        a, b = [correlate.compile_ring(self.db, name) for name in ('wide','ragged')]
        self.assertEqual(a['basis'], b['basis'])
        self.assertEqual(a['peaks'], b['peaks'])
        self.assertEqual(b['values'], [0, 14, 0, 0, -2])

    def test_strength_ranking_marks_true_zeros(self):
        build(self.db)
        values = correlate.rank_lags(self.db, 'scan', 4)
        self.assertEqual(values['positions'], [dict(phase=1, signal=5), dict(phase=3, signal=4),
                                               dict(phase=0, signal=0), dict(phase=2, signal=0)])
        self.assertEqual(values['tied_maxima'], 1)
        self.assertEqual(correlate.peak_margin(self.db, 'scan')['margin'], 1)

    def test_observed_piece_attribution_counts_real_zero(self):
        build(self.db, pieces=[FOUR, [w('camera', 0, 0)]])
        calc = correlate.overlap(self.db, 'scan', 0)
        self.assertEqual((calc['same_piece'], calc['cross_piece'], calc['missing']), (0, 1, 3))
        info = correlate.scanner_levels(self.db, 'scan')['sides']
        self.assertEqual(info['camera']['samples'], 3)
        self.assertEqual(info['camera']['energy'], 5)

    def test_contour_preserves_cross_seam_and_full_ring(self):
        rows = [w('master', 0, 1)] + [w('camera', slot, strength) for slot, strength in enumerate([8, 2, 0, 8])]
        build(self.db, pieces=[rows])
        self.assertEqual(correlate.contours(self.db, 'scan', 0)['spans'], [[3, 2]])
        self.assertEqual(correlate.contours(self.db, 'scan', 8)['spans'], [[0, 4]])
        view = correlate.strongest(self.db, 'scan', 3, 3)
        self.assertEqual((view['sector'], view['phases']), ([3,0,1], [3,0]))

    def test_all_signed_zero_track_has_no_arbitrary_support_error(self):
        build(self.db, pieces=[[w('master', 0, 0), w('camera', 1, -7)]])
        details = correlate.peak_margin(self.db, 'scan')
        self.assertEqual(details['peaks'], [0, 1, 2, 3])
        self.assertIsNone(details['margin'])
        self.assertEqual(details['zero_energy'], ['master'])

    def test_inverse_lags_are_separate_from_fixed_phases(self):
        build(self.db)
        report = correlate.reverse_pair_diagnostic(self.db, 'scan')
        self.assertEqual(report['fixed'], [dict(phase=0, signal=0), dict(phase=2, signal=0)])
        self.assertEqual(report['pairs'], [dict(positive=1, negative=3, sum=9, contrast=1)])

    def test_refuses_unsealed_or_wrong_width_compare(self):
        build(self.db, 'unsealed', ready=False)
        with self.assertRaisesRegex(Refused, 'seal'):
            correlate.compile_ring(self.db, 'unsealed')
        build(self.db, 'four')
        build(self.db, 'five', width=5)
        with self.assertRaisesRegex(Refused, 'different widths'):
            correlate.compare_tracks(self.db, 'four', 'five')
