"""Reject noisy/overlapping evidence instead of inventing a numeric target."""
from pathlib import Path
import math
import sys
import unittest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "solution/qualification"))
from official_evidence import compare


def report(values, cases=None):
    return {
        'protocol_sha256': 'same', 'baseline_sha256': 'same',
        'evaluations': [{'speedup': value,
                         'per_case': (cases[i] if cases is not None else {'case': value})}
                        for i, value in enumerate(values)],
    }


class AttainableTarget(unittest.TestCase):
    def test_target_is_achieved_by_all_references_and_is_not_a_preset_number(self):
        reference = [1.06342, 1.0635, 1.064, 1.0645, 1.065, 1.0651]
        result = compare(report([1.0001]*6), report([1.02]*6), report(reference))
        proposal = result['target_proposal']
        self.assertTrue(proposal['supported'])
        self.assertEqual(proposal['target_speedup'], 1.0634)
        self.assertLessEqual(proposal['target_speedup'], min(reference))
        self.assertGreater(proposal['target_speedup'], 1.02 + proposal['required_separation_margin'])

    def test_overlapping_control_and_reference_ranges_have_no_target(self):
        proposal = compare(report([1.]*6), report([1.02,1.04]*3),
                           report([1.03,1.05]*3))['target_proposal']
        self.assertFalse(proposal['supported'])
        self.assertIsNone(proposal['target_speedup'])

    def test_host_spread_cannot_be_used_as_optimization_headroom(self):
        proposal = compare(report([1.]*6), report([1.02]*6),
                           report([1.04,1.041,1.042,1.043,1.044,1.06]))['target_proposal']
        self.assertFalse(proposal['supported'])

    def test_identity_noise_blocks_an_optimistic_anchor(self):
        proposal = compare(report([1.006]*6), report([1.02]*6),
                           report([1.07]*6))['target_proposal']
        self.assertFalse(proposal['supported'])

    def test_mixed_case_control_envelope_prevents_regression_inflating_the_gap(self):
        identity = report([1.]*6, [{'a': 1., 'b': 1.}]*6)
        vector = report([1.]*6, [{'a': 1.10, 'b': .90}]*3 + [{'a': .90, 'b': 1.10}]*3)
        reference = report([1.05]*6, [{'a': 1.05, 'b': 1.05}]*6)
        proposal = compare(identity, vector, reference)['target_proposal']
        self.assertAlmostEqual(proposal['best_baseline_or_vector_case_envelope'], 1.10)
        self.assertFalse(proposal['supported'])

    def test_opposite_identity_case_biases_cannot_cancel_into_a_supported_target(self):
        identity = report([math.sqrt(1.02 * .98)]*6, [{'a': 1.02, 'b': .98}]*6)
        vector = report([1.01]*6, [{'a': 1.01, 'b': 1.01}]*6)
        reference = report([1.10]*6, [{'a': 1.10, 'b': 1.10}]*6)
        proposal = compare(identity, vector, reference)['target_proposal']
        self.assertTrue(proposal['identity_aggregates_within_point_three_percent'])
        self.assertFalse(proposal['identity_cases_within_one_percent'])
        self.assertFalse(proposal['supported'])
        self.assertIsNone(proposal['target_speedup'])


if __name__ == '__main__':
    unittest.main()
