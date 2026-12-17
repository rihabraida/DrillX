import copy
import unittest

from Diagraphie.drillx.correction_plan import check_revision, preview_plan
from Diagraphie.drillx.parser import DataError, parse_csv
from Diagraphie.drillx.processing import apply


class CorrectionPlanTests(unittest.TestCase):
    def setUp(self):
        self.data = parse_csv(b'sample,depth_m,K_pct,U_ppm,chi2,speed_m_min\n10,0,2,1,1,2\n20,0.1,4,2,6,6\n30,0.2,100,,1,2\n40,0.3,8,4,1,2\n50,0.4,10,5,1,2\n', 'draft.csv')
        apply(self.data)

    def numeric(self, kind='replace', **kwargs):
        return dict(kind=kind, field='K_pct', scope='sample', sample=30,
                    value=12.345, reason='Operator verified', **kwargs)

    def test_preview_does_not_mutate_and_matches_applied_values(self):
        before = copy.deepcopy(self.data)
        actions = [self.numeric(), {'kind': 'smooth', 'window_m': .4}, {'kind': 'despike', 'enabled': True}]
        result = preview_plan(self.data, actions)
        self.assertEqual(self.data, before)
        self.assertEqual(result['processed'][2]['K_pct'], 12.345)
        self.assertTrue(result['edits'][0]['preserve_value'])
        self.assertGreater(result['changed_cells'], 0)
        apply(self.data, result['options'], result['edits'])
        fields = ('K_pct', 'U_ppm', 'depth_m', 'qc_flags', 'manual')
        self.assertEqual([[r[f] for f in fields] for r in result['processed']],
                         [[r[f] for f in fields] for r in self.data['processed']])
        self.assertEqual(self.data['raw'], before['raw'])
        self.assertEqual(self.data['spectra'], before['spectra'])

    def test_interval_uses_original_depths_even_after_a_shift(self):
        apply(self.data, {'depth_shift': 3})
        result = preview_plan(self.data, [dict(kind='offset', field='K_pct', scope='interval', top_m=.1, bottom_m=.2, value=2, reason='Calibration')])
        self.assertEqual([r['K_pct'] for r in result['processed']], [2, 6, 102, 8, 10])
        self.assertEqual(result['processed'][1]['depth_m'], 3.1)
        self.assertEqual(result['summaries'][0]['affected'], 2)

    def test_adjustments_compose_and_skip_missing_values(self):
        actions = [dict(kind='offset', field='U_ppm', scope='all', value=2, reason='Calibration'),
                   dict(kind='scale', field='U_ppm', scope='all', value=3, reason='Calibration')]
        result = preview_plan(self.data, actions)
        self.assertEqual([r['U_ppm'] for r in result['processed']], [9, 12, None, 18, 21])
        self.assertEqual(result['summaries'][0]['skipped'], 1)
        self.assertTrue(all(not e['preserve_value'] for e in result['edits']))

    def test_offset_and_scale_are_filtered_once_from_input_values(self):
        apply(self.data, {'smooth_m': .4})
        result = preview_plan(self.data, [dict(kind='offset', field='K_pct', scope='all', value=2, reason='Calibration')])
        for before, after in zip(self.data['processed'], result['processed']):
            self.assertAlmostEqual(after['K_pct'], before['K_pct']+2)

    def test_fill_missing_and_remove_override(self):
        action = self.numeric()
        action.update(field='U_ppm', value=0)
        result = preview_plan(self.data, [action])
        self.assertEqual(result['processed'][2]['U_ppm'], 0)
        apply(self.data, result['options'], result['edits'])
        removed = preview_plan(self.data, [dict(kind='remove_manual', field='U_ppm', scope='sample', sample=30)])
        self.assertIsNone(removed['processed'][2]['U_ppm'])
        self.assertEqual(removed['edits'], [])

    def test_global_parameters_replace_previous_values_and_update_flags(self):
        result = preview_plan(self.data, [dict(kind='depth', value=.5), dict(kind='depth', value=.1),
                                          dict(kind='qc', chi2_limit=10, speed_limit=10)])
        self.assertEqual(result['processed'][0]['depth_m'], .1)
        self.assertNotIn('High Chi²', result['processed'][1]['qc_flags'])
        self.assertNotIn('High speed (candidate)', result['processed'][1]['qc_flags'])

    def test_invalid_drafts_and_stale_revisions(self):
        bad = [None, {}, [None], [{'kind': []}], [{'kind': 'unknown'}],
               [dict(kind='replace', field=[], scope='all')],
               [dict(kind='replace', field='K_pct', scope=[], value=1)],
               [dict(kind='replace', field='K_pct', scope='sample', sample=True, value=2, reason='Reason')],
               [dict(kind='replace', field='K_pct', scope='interval', top_m=4, bottom_m=2, value=2, reason='Reason')],
               [dict(kind='offset', field='K_pct', scope='interval', top_m=4, bottom_m=5, value=2, reason='Reason')],
               [dict(kind='replace', field='K_pct', scope='all', value=True, reason='Reason')],
               [dict(kind='replace', field='K_pct', scope='all', value=1, reason='')],
               [dict(kind='scale', field='K_pct', scope='all', value=1e9, reason='Overflow')],
               [dict(kind='smooth', window_m=-1)], [dict(kind='despike', enabled='yes')],
               [dict(kind='depth', value=float('nan'))], [dict(kind='qc', chi2_limit=0, speed_limit=5)]]
        before = copy.deepcopy(self.data)
        for actions in bad:
            with self.subTest(actions=actions), self.assertRaises(DataError):
                preview_plan(self.data, actions)
        for revision in (0, None, True, '1', 1.0):
            with self.subTest(revision=revision), self.assertRaises(DataError):
                check_revision(self.data, revision)
        check_revision(self.data, 1)
        self.assertEqual(self.data, before)

    def test_large_preview_counts_all_changes_but_limits_table(self):
        data = parse_csv(('depth_m,K_pct\n'+'\n'.join(f'{i},1' for i in range(150))).encode(), 'large.csv')
        apply(data)
        result = preview_plan(data, [dict(kind='scale', field='K_pct', scope='all', value=2, reason='Calibration')])
        self.assertEqual(result['changed_cells'], 150)
        self.assertEqual(result['changed_samples'], 150)
        self.assertEqual(len(result['changes']), 100)
