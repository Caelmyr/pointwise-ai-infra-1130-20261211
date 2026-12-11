from duomark import capture
from duomark.db import Refused
from support import FOUR, Work, build, w


class TestCapture(Work):
    def test_masks_keep_explicit_zero_and_real_physical_slots(self):
        readings = [None, w('master', 0, 0), w('camera', 3, -1), None]
        build(self.db, pieces=[readings])
        result = capture.coverage(self.db, 'scan')
        self.assertEqual(result['sides']['master'], dict(slots=1, missing=[[1, 4]], explicit_zero=1, negatives=0))
        self.assertEqual(result['sides']['camera'], dict(slots=1, missing=[[0, 3]], explicit_zero=0, negatives=1))
        self.assertEqual(capture.window(self.db, 'scan', 'master', 3, 2)['slots'],
                         [dict(slot=3, amplitude=0, recorded=False, piece=None),
                          dict(slot=0, amplitude=0, recorded=True, piece='batch-0')])

    def test_wholly_masked_side_cannot_publish_basis(self):
        build(self.db, pieces=[[None, w('camera', 3, 0)]], ready=False)
        with self.assertRaisesRegex(Refused, 'both scanner sides'):
            capture.freeze(self.db, 'scan')
        self.assertFalse(capture.coverage(self.db, 'scan')['sealed'])
        capture.put_piece(self.db, 'scan', 'other', [w('master', 1, 0)])
        self.assertEqual(capture.freeze(self.db, 'scan')['observed'], 2)

    def test_partial_conflict_rolls_back_receipts_and_data(self):
        build(self.db, pieces=[FOUR], ready=False)
        with self.assertRaisesRegex(Refused, 'slot conflicts'):
            capture.put_piece(self.db, 'scan', 'bad', [w('camera', 0, 3), w('camera', 3, 5)])
        result = capture.window(self.db, 'scan', 'camera', 0, 4)['slots']
        self.assertFalse(result[0]['recorded'])
        self.assertEqual(result[3]['amplitude'], 2)
        with self.assertRaises(Refused):
            capture.intake_receipt(self.db, 'scan', 'bad')

    def test_normalized_retry_preserves_first_piece(self):
        build(self.db, pieces=[FOUR], ready=False)
        repeated = capture.put_piece(self.db, 'scan', 'batch-0', [FOUR[3], None, FOUR[0], FOUR[1], FOUR[2], FOUR[1]])
        self.assertTrue(repeated['repeated'])
        self.assertEqual(repeated['accepted'], 4)
        self.assertEqual(capture.put_piece(self.db, 'scan', 'new', [FOUR[1]])['accepted'], 0)
        seen = capture.window(self.db, 'scan', 'master', 2, 1)['slots'][0]
        self.assertEqual(seen['piece'], 'batch-0')
        with self.assertRaisesRegex(Refused, 'piece identity'):
            capture.put_piece(self.db, 'scan', 'batch-0', [FOUR[0]])

    def test_frozen_basis_excludes_transport_cuts_and_order(self):
        whole = build(self.db, 'whole')
        split = build(self.db, 'split', pieces=[[FOUR[3]], [FOUR[2], None], FOUR[:2], [FOUR[3]]])
        self.assertEqual(whole['basis'], split['basis'])
        self.assertEqual((whole['observed'], split['observed']), (4, 4))
        self.assertTrue(capture.verify(self.db, 'split')['intact'])

    def test_profiles_can_retry_frozen_slots_but_not_add(self):
        before = build(self.db)
        self.assertEqual(capture.put_piece(self.db, 'scan', 'old-content', [FOUR[2]])['accepted'], 0)
        with self.assertRaisesRegex(Refused, 'after sealing'):
            capture.put_piece(self.db, 'scan', 'late', [w('camera', 2, 3)])
        after = capture.freeze(self.db, 'scan')
        self.assertEqual(before, after)
        self.assertEqual(len(capture.receipts(self.db, 'scan')['receipts']), 1)

    def test_revision_difference_marks_absence_separately_from_explicit_zero(self):
        build(self.db, 'left')
        build(self.db, 'right', pieces=[FOUR[:3]+[w('camera', 0, 0)]])
        drift = capture.revision_difference(self.db, 'left', 'right')
        self.assertEqual(drift['shifts'], [dict(side='camera', slot=0, first=None, second=0),
                                          dict(side='camera', slot=3, first=2, second=None)])

    def test_bad_types_never_masquerade_as_numbers(self):
        build(self.db, pieces=[], ready=False)
        for reading in [w('master', True, 0), w('camera', 1, True), w('camera', 4, 1), w('right', 1, 0)]:
            with self.subTest(reading=reading), self.assertRaises(Refused):
                capture.put_piece(self.db, 'scan', 'invalid', [reading])
        self.assertEqual(capture.receipts(self.db, 'scan')['receipts'], [])

    def test_piece_pages_preserve_admission_and_cut_identity_separately(self):
        build(self.db, pieces=[FOUR, [FOUR[-1]], []])
        first = capture.receipts(self.db, 'scan', limit=1)
        remainder = capture.receipts(self.db, 'scan', after=first['next'], limit=2)
        self.assertEqual(first['receipts'][0]['accepted'], 4)
        self.assertEqual(first['next'], 'batch-0')
        self.assertEqual([row['accepted'] for row in remainder['receipts']], [0,0])
        self.assertNotEqual(remainder['receipts'][0]['fingerprint'], remainder['receipts'][1]['fingerprint'])
        self.assertIsNone(remainder['next'])
