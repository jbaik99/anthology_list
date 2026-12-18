"""Paired host drift and reciprocal comparisons, without GPU execution."""
import copy
import json
import math
from pathlib import Path
import statistics
import sys
import unittest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / 'environment/workspace/runtime'))
from timing_stats import summarize_pairs
from stability import summarize_identity


def correlated_host_states(speedup):
    pairs = []
    for index in range(96):
        penalty = 1.04 if index % 2 else 1.2
        for first in (0, 1):
            state = 2. if first == 1 and penalty == 1.04 else 1.
            pairs.append({'order': [first, 1 - first], 'runs': {
                '0': {'seconds': state * speedup * (penalty if first == 0 else 1)},
                '1': {'seconds': state * (penalty if first == 1 else 1)}}})
    return pairs


class PairedMedian(unittest.TestCase):
    def test_correlated_host_states_do_not_destroy_pairwise_comparisons(self):
        for speedup in (1., 1.03, .97):
            pairs = correlated_host_states(speedup)
            before = copy.deepcopy(pairs)
            self.assertAlmostEqual(summarize_pairs(pairs)['speedup'], speedup)
            self.assertEqual(pairs, before)
        # Separate marginal quantiles lose the common state within a pair.
        pairs = correlated_host_states(1.)
        ratios = []
        for first in (0, 1):
            samples = {key: [p['runs'][key]['seconds'] for p in pairs
                             if p['order'][0] == first] for key in ('0', '1')}
            q = {key: statistics.quantiles(values, n=4, method='inclusive')[0]
                 for key, values in samples.items()}
            ratios.append(q['0'] / q['1'])
        self.assertGreater(abs(math.sqrt(ratios[0] * ratios[1]) - 1), .01)

    def test_swapping_implementations_reciprocates_even_sample_medians(self):
        pairs = []
        for first in (0, 1):
            for ratio in (.2, .7, 1.1, 3.):
                pairs.append({'order': [first, 1-first], 'runs': {
                    '0': {'seconds': ratio}, '1': {'seconds': 1.}}})
        swapped = [{'order': [1-i for i in p['order']], 'runs': {
                    '0': p['runs']['1'], '1': p['runs']['0']}} for p in pairs]
        self.assertAlmostEqual(summarize_pairs(pairs)['speedup'] *
                               summarize_pairs(swapped)['speedup'], 1.)

    def test_latest_trace_is_retained_with_its_original_failure(self):
        fixture = json.loads((Path(__file__).with_name('fixtures') /
                              'baseline-estimator-af5.json').read_text())
        self.assertEqual(fixture['original_status'], 'measurement_unstable')
        self.assertFalse(fixture['original_summary']['passed'])
        self.assertAlmostEqual(fixture['original_summary']['speedup'], .9858501257553518)
        self.assertEqual(len(fixture['pairs']), 192)
        summary = summarize_identity(fixture['pairs'], 192)
        self.assertEqual(summary['thresholds'], fixture['original_summary']['thresholds'])
        self.assertTrue(summary['passed'])
        self.assertLess(abs(summary['speedup'] - 1.), .003)


if __name__ == '__main__':
    unittest.main()
