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
    def test_recorded_small_jitter_and_signed_bias_are_classified_separately(self):
        # Baseline-only controls from 41182458192, before any submitted kernel.
        # The source v2 run remains failed; this is a regression replay only.
        recorded = [
            [(118.978,115.618),(112.155,112.357),(118.881,114.128),(124.570,124.066),
             (122.208,115.467),(113.268,112.235),(114.428,113.553),(116.187,113.256),
             (132.205,120.237),(113.165,113.617),(122.958,116.307),(113.758,116.676)],
            [(108.867,115.169),(108.798,109.252),(110.058,108.579),(114.803,111.917),
             (110.088,107.116),(110.972,119.591),(117.440,109.123),(109.616,108.258),
             (106.446,105.402),(108.790,108.727),(109.046,107.016),(112.645,113.544)],
            [(109.342,118.911),(114.137,121.197),(107.423,106.246),(111.746,117.102),
             (107.403,108.884),(107.083,109.318),(114.542,112.734),(111.288,111.196),
             (111.679,106.522),(112.888,106.613),(114.768,108.647),(109.913,109.176)],
        ]
        # The first record has over 2% signed paired-order bias. Pooling
        # previously hid it below 1%; the fixed limit must now refuse it.
        # None of the three records contains a 1.5x second latency mode.
        for measurements, accepted in zip(recorded, (False, True, True)):
            pairs = [{'order': [i % 2, 1-i % 2], 'runs': {
                '0': {'seconds': a*1e-6}, '1': {'seconds': b*1e-6}}}
                for i, (a, b) in enumerate(measurements)]
            with self.subTest(measurements=measurements):
                summary = summarize_identity(pairs)
                self.assertEqual(summary['passed'], accepted, summary)
                if accepted:
                    self.assertLess(abs(summary['speedup']-1), .01)
                else:
                    self.assertGreater(summary['speedup'], 1.02)
                    self.assertEqual(summary['reasons'],
                                     ['trusted identity differs from unity by more than 1%'])
                self.assertEqual(summary['slow_fraction'], {'0': 0., '1': 0.})
                self.assertEqual(len(pairs), 12)

    def test_recorded_large_doubling_episode_is_still_refused(self):
        # The old 1.635x identical-code case must not become a valid control.
        measurements = [(5.474,2.636),(2.635,2.609),(6.453,2.626),(2.634,2.618),
            (5.401,2.632),(2.650,2.609),(5.464,2.624),(13.410,5.456),
            (5.545,2.613),(2.622,5.754),(5.762,2.621),(15.438,5.253)]
        pairs = [{'order': [i % 2, 1-i % 2], 'runs': {
            '0': {'seconds': a*.001}, '1': {'seconds': b*.001}}}
            for i, (a, b) in enumerate(measurements)]
        summary = summarize_identity(pairs)
        self.assertFalse(summary['passed'])
        self.assertIn('trusted baseline latency has a sustained second mode', summary['reasons'])

    def test_recorded_8817_baseline_second_mode_remains_refused(self):
        fixture = json.loads((Path(__file__).with_name("fixtures") /
                              "baseline-mode-8817.json").read_text())
        self.assertEqual(fixture["source_head"],
                         "8817daae248d5c66f42508ff8650ce6d1317ce1e")
        summary = summarize_identity(fixture["pairs"], 192)
        self.assertFalse(summary["passed"])
        self.assertEqual(summary["reasons"],
                         ["trusted baseline latency has a sustained second mode"])
        self.assertEqual(summary["slow_fraction"], {"0": 42/192, "1": 42/192})
        self.assertLess(abs(summary["speedup"] - 1), .01)

    def test_stable_fast_and_slow_hosts_are_both_accepted(self):
        for seconds in (.00005, .02, .2):
            self.assertTrue(summarize_identity(raw_pairs(seconds, seconds))['passed'])

    def test_41001_failed_control_is_not_made_valid_by_the_transport_repair(self):
        fixture = json.loads((Path(__file__).with_name("fixtures") /
                              "baseline-mode-41001.json").read_text())
        summary = summarize_identity(fixture["pairs"],192)
        self.assertFalse(summary["passed"])
        self.assertEqual(summary["reasons"],
                         ["trusted identity differs from unity by more than 1%",
                          "trusted baseline latency has a sustained second mode"])
        self.assertEqual(summary["slow_fraction"],{"0":71/192,"1":77/192})
        self.assertLess(summary["speedup"], .99)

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

    def test_expanded_controls_require_every_predeclared_pair(self):
        for count in (48, 192):
            pairs = [{'order': [i % 2, 1-i % 2], 'runs': {
                '0': {'seconds': 1.}, '1': {'seconds': 1.}}} for i in range(count)]
            self.assertTrue(summarize_identity(pairs, count)['passed'])
            with self.assertRaises(ValueError):
                summarize_identity(pairs[:-2], count)
            for pair in pairs:
                pair['runs']['1']['seconds'] = 1.03
            self.assertFalse(summarize_identity(pairs, count)['passed'])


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
        settings = json.loads((TASK/'environment/workspace/runtime/settings.json').read_text())
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with mock.patch.object(evaluate, 'REPORTS', root), \
                 mock.patch.object(evaluate, 'Worker', return_value=worker) as factory, \
                 mock.patch.object(fixtures, 'make_fixture', return_value=object()):
                try:
                    evaluate.run_identity_stability(16, 256, 4, 'TRUSTED', {}, root,
                                                    settings, 123., report, 'before')
                except (evaluate.EnvironmentFailure, evaluate.EnvironmentUnsupported):
                    worker.close.assert_called_once()
                    self.assertEqual(factory.call_args.args[2:4], ('TRUSTED', 'TRUSTED'))
                    raise
        return worker, factory, report

    def test_both_slots_use_trusted_baseline_and_every_output_is_checked(self):
        worker, factory, report = self.run_control()
        self.assertEqual(factory.call_args.args[2:4], ('TRUSTED', 'TRUSTED'))
        self.assertEqual(worker.prepare.call_count, 388)
        self.assertEqual(worker.inspect.call_count, 388)
        self.assertEqual(len(report['stability_controls'][0]['warmup_pairs']), 2)
        self.assertEqual(len(report['stability_controls'][0]['pairs']), 192)
        self.assertTrue(report['stability_controls'][0]['summary']['passed'])
        worker.close.assert_called_once()

    def test_bad_identity_is_an_environment_refusal(self):
        with self.assertRaises(evaluate.MeasurementUnstable):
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
                    side_effect=evaluate.MeasurementUnstable('trusted identity unstable')), \
                 contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(evaluate.main([]), 1)
            self.assertFalse((root/'reward.json').exists())
            self.assertFalse((root/'environment_unsupported.json').exists())
            self.assertTrue((root/'measurement_unstable.json').exists())

    def test_pretest_admission_can_request_a_compatible_host(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with mock.patch.object(evaluate, 'REPORTS', root), \
                 mock.patch.object(evaluate, 'run_evaluation',
                    side_effect=evaluate.EnvironmentUnsupported('unaudited driver')), \
                 contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(evaluate.main([]), 1)
            self.assertTrue((root/'environment_unsupported.json').exists())
            self.assertFalse((root/'measurement_unstable.json').exists())
            self.assertFalse((root/'reward.json').exists())

    def test_unsupported_after_any_test_cannot_request_a_retry(self):
        for field in ('cases', 'stability_controls'):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                def tested_then_failed(submission, quick, report):
                    report[field] = [{'executed': 'SYNTHETIC'}]
                    raise evaluate.EnvironmentUnsupported('late failure')
                with mock.patch.object(evaluate, 'REPORTS', root), \
                     mock.patch.object(evaluate, 'run_evaluation', side_effect=tested_then_failed), \
                     contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(evaluate.main([]), 1)
                self.assertFalse((root/'environment_unsupported.json').exists())
                self.assertFalse((root/'reward.json').exists())
                self.assertEqual(json.loads((root/'details.json').read_text())['status'],
                                 'environment_error')

    def test_receipt_binds_guard_and_both_supervisors(self):
        runtimes = [TASK/'environment/workspace/runtime', TASK/'tests/runtime']
        receipts = [protocol_receipt(p, json.loads((p/'settings.json').read_text())) for p in runtimes]
        self.assertEqual(receipts[0], receipts[1])
        self.assertIn('stability.py', receipts[0]['source_sha256'])
        self.assertIn('supervisor_sha256', receipts[0])


if __name__ == '__main__':
    unittest.main()
