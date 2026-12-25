import json
import unittest

from analysis.analyze import discover
from analysis.evaluate_stability import run_fold, across_folds
from project_paths import RESULTS


class TestRollingStability(unittest.TestCase):
    def test_future_only_candidate_and_threshold_do_not_leak(self):
        a = '구조(기둥벽):철골조'
        b = '장소대:산업시설'
        initial = [
            (2020, (a, b), 10., 1.),
            (2021, (a, '장소대:주거'), 1., 0.),
            (2021, ('구조(기둥벽):벽돌조', b), 1., 0.),
        ]
        future = '건물규모:저층(1~2)'
        rows = initial + [(2022, (a, b, future), 10000., 1.)] * 30
        amounts = {2020: [1., 10.], 2021: [1., 2.], 2022: [1e6] * 30}
        fold = run_fold(rows, amounts, 2021)
        self.assertEqual(fold['property_threshold_thousand_krw'], 10.)
        self.assertEqual(fold['train_building_fires'], 3)
        self.assertEqual(fold['test_building_fires'], 30)
        expected = discover([r[1] for r in initial])
        self.assertEqual({(r['a'], r['b']) for r in fold['targets']['prop']['rules']},
                         set(expected))
        for r in fold['targets']['prop']['rules']:
            self.assertNotIn(future, (r['a'], r['b']))
        self.assertEqual(fold['targets']['prop']['test_events'], 30)
        self.assertEqual(fold['targets']['cas']['test_events'], 30)

    def test_saved_fold_invariants(self):
        d = json.loads((RESULTS / 'stability-evaluation.json').read_text(encoding='utf-8'))
        self.assertEqual([f['test_year'] for f in d['folds']], [2022, 2023, 2024, 2025])
        counts = [3, 4, 4, 6]
        self.assertEqual([f['targets']['prop']['selected'] for f in d['folds']], counts)
        self.assertEqual([f['targets']['prop']['replicated'] for f in d['folds']], [2, 3, 3, 2])
        self.assertEqual([f['targets']['cas']['selected'] for f in d['folds']], [0, 0, 1, 1])
        self.assertEqual(sum(f['targets']['cas']['replicated'] for f in d['folds']), 0)
        for f in d['folds']:
            lim = f['alpha_per_pair_target']
            self.assertEqual(f['train_years'], list(range(2020, f['test_year'])))
            self.assertAlmostEqual(lim, .05 / (2 * f['candidate_count']))
            for t in ('prop', 'cas'):
                v = f['targets'][t]
                self.assertEqual(len(v['rules']), f['candidate_count'])
                for r in v['rules']:
                    self.assertEqual(r['selected'], r['train']['p'] < lim)
                    self.assertEqual(r['replicated'], r['selected'] and r['test']['p'] < lim)
                    self.assertEqual(r['next_year_positive'], (r['test']['gap'] or 0) > 0)
                    for part in ('train', 'test'):
                        groups = r[part]['groups']
                        total = f[part + '_building_fires']
                        self.assertTrue(all(0 <= h <= n for n, h in groups))
                        self.assertLessEqual(sum(n for n, h in groups), total)
                        self.assertAlmostEqual(r[part]['comparison_coverage'],
                                               sum(n for n, h in groups) / total)
                        self.assertAlmostEqual(r[part]['joint_support'], groups[0][0] / total)

    def test_history_distinguishes_missing_candidate_from_rejection(self):
        rule = {'a': 'A', 'b': 'B', 'selected': True, 'replicated': False}
        folds = [
            {'test_year': 2022, 'targets': {'prop': {'rules': []}}},
            {'test_year': 2023, 'targets': {'prop': {'rules': [{**rule, 'selected': False}]}}},
            {'test_year': 2024, 'targets': {'prop': {'rules': [rule]}}},
            {'test_year': 2025, 'targets': {'prop': {'rules': [{**rule, 'replicated': True}]}}},
        ]
        h = across_folds(folds, 'prop')[0]
        self.assertEqual([x['state'] for x in h['states']],
                         ['not_candidate', 'not_selected', 'failed_replication', 'replicated'])
        self.assertEqual((h['selected_folds'], h['replicated_folds']), (2, 1))


if __name__ == '__main__':
    unittest.main()
