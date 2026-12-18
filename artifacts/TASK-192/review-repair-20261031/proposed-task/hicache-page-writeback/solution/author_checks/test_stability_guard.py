"""Exercise independent controls and known host episodes; no GPU performance claims."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK/'environment/workspace/runtime'))
import evaluate
import fixtures
from stability import CONTROL_PAIRS, summarize_controls, summarize_identity
from timing_stats import protocol_receipt


def raw_pairs(first=1., second=1., *, slow=False):
    pairs = []
    for i in range(CONTROL_PAIRS):
        a = first * (2 if slow and i < 4 else 1)
        pairs.append({'order': [i % 2, 1-i % 2],
                      'runs': {'0': {'seconds': a}, '1': {'seconds': second}}})
    return pairs


class FixedStabilityRules(unittest.TestCase):
    def test_stable_fast_and_slow_hosts_are_both_accepted(self):
        for seconds in (.00005, .02, .2):
            self.assertTrue(summarize_identity(raw_pairs(seconds, seconds))['passed'])

    def test_positive_and_negative_identity_bias_are_both_refused(self):
        for a, b in ((1.03, 1.), (1., 1.03)):
            self.assertFalse(summarize_identity(raw_pairs(a, b))['passed'])

    def test_multisample_second_mode_is_detected_without_candidate_timings(self):
        self.assertFalse(summarize_identity(raw_pairs(slow=True))['passed'])

    def test_one_isolated_spike_is_retained_and_tolerated(self):
        pairs = raw_pairs()
        pairs[0]['runs']['0']['seconds'] = 2
        self.assertTrue(summarize_identity(pairs)['passed'])
        self.assertEqual(len(pairs), CONTROL_PAIRS)
        self.assertEqual(pairs[0]['runs']['0']['seconds'], 2)

    def test_aggregate_is_checked_even_when_each_control_is_within_one_percent(self):
        controls = [{'summary': summarize_identity(raw_pairs(1.005, 1.))} for _ in range(4)]
        self.assertTrue(all(c['summary']['passed'] for c in controls))
        self.assertFalse(summarize_controls(controls)['passed'])

    def test_imbalanced_or_missing_controls_cannot_pass(self):
        with self.assertRaises(ValueError):
            summarize_identity(raw_pairs()[:-1])
        self.assertFalse(summarize_controls([])['passed'])


class TrustedWorkerControl(unittest.TestCase):
    def run_control(self, slow=False, invalid=False):
        worker = mock.Mock(device='SYNTHETIC-NOT-GPU')
        worker.timed_call.return_value = .001
        worker.inspect.return_value = {'copies': 0, 'chunks': 1}
        worker.diagnostics.return_value = {}
        if slow:
            counter = 0
            def timing(module, plan, pages):
                nonlocal counter
                counter += 1
                return .002 if counter > 4 and module == 0 else .001
            worker.timed_call.side_effect = timing
        if invalid:
            worker.inspect.side_effect = evaluate.InvalidSubmission('trusted bytes differ')
        report = {'stability_mapping_bucket': 'SYNTHETIC'}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with mock.patch.object(evaluate, 'REPORTS', root), \
                 mock.patch.object(evaluate, 'Worker', return_value=worker) as factory, \
                 mock.patch.object(fixtures, 'make_fixture', return_value=object()):
                try:
                    evaluate.run_identity_stability(16, 256, 4, 'TRUSTED', {}, root,
                                                    {}, 123., report, 'before')
                except (evaluate.EnvironmentFailure, evaluate.EnvironmentUnsupported):
                    worker.close.assert_called_once()
                    self.assertEqual(factory.call_args.args[2:4], ('TRUSTED', 'TRUSTED'))
                    raise
        return worker, factory, report

    def test_both_slots_use_trusted_baseline_and_every_output_is_checked(self):
        worker, factory, report = self.run_control()
        self.assertEqual(factory.call_args.args[2:4], ('TRUSTED', 'TRUSTED'))
        self.assertEqual(worker.prepare.call_count, 28)
        self.assertEqual(worker.inspect.call_count, 28)
        self.assertEqual(len(report['stability_controls'][0]['warmup_pairs']), 2)
        self.assertEqual(len(report['stability_controls'][0]['pairs']), 12)
        self.assertTrue(report['stability_controls'][0]['summary']['passed'])
        worker.close.assert_called_once()

    def test_bad_identity_is_an_environment_refusal(self):
        with self.assertRaises(evaluate.EnvironmentUnsupported):
            self.run_control(slow=True)

    def test_bad_trusted_bytes_are_infrastructure_failure_not_candidate_zero(self):
        with self.assertRaises(evaluate.EnvironmentFailure) as error:
            self.run_control(invalid=True)
        self.assertNotIsInstance(error.exception, evaluate.InvalidSubmission)

    def test_full_entrypoint_leaves_no_score_on_stability_refusal(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'reward.json').write_text('stale success')
            with mock.patch.object(evaluate, 'REPORTS', root), \
                 mock.patch.object(evaluate, 'run_evaluation',
                    side_effect=evaluate.EnvironmentUnsupported('trusted identity unstable')), \
                 contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(evaluate.main([]), 1)
            self.assertFalse((root/'reward.json').exists())
            self.assertTrue((root/'environment_unsupported.json').exists())

    def test_receipt_binds_guard_and_both_supervisors(self):
        runtimes = [TASK/'environment/workspace/runtime', TASK/'tests/runtime']
        receipts = [protocol_receipt(p, json.loads((p/'settings.json').read_text())) for p in runtimes]
        self.assertEqual(receipts[0], receipts[1])
        self.assertIn('stability.py', receipts[0]['source_sha256'])
        self.assertIn('supervisor_sha256', receipts[0])


if __name__ == '__main__':
    unittest.main()
