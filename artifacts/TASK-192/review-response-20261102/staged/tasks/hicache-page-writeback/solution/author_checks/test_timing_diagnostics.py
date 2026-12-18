"""Observe scheduler counters without changing the fixed stability decision."""
from pathlib import Path
import sys
import unittest
from unittest import mock

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK/'environment/workspace/runtime'))
import timing_diagnostics as diag
from stability import CONTROL_PAIRS, summarize_identity


class TimingDiagnostics(unittest.TestCase):
    def test_reads_worker_counters_without_cuda_or_worker_messages(self):
        with mock.patch.object(Path, 'read_text', return_value='100 200 3\n') as read:
            self.assertEqual(diag.worker_schedule(123), {
                'available': True, 'running_ns': 100, 'waiting_ns': 200, 'timeslices': 3})
            read.assert_called_once_with()

    def test_unavailable_malformed_and_disabled_counters_do_not_refuse_a_host(self):
        self.assertFalse(diag.worker_schedule(None)['available'])
        for value in ('0 0 0', '1 2', '-1 2 3', 'not counters'):
            with self.subTest(value=value), mock.patch.object(Path, 'read_text', return_value=value):
                self.assertFalse(diag.worker_schedule(123)['available'])
        with mock.patch.object(Path, 'read_text', side_effect=PermissionError()):
            self.assertFalse(diag.worker_schedule(123)['available'])

    def test_cpu_usage_and_waiting_are_kept_in_explicitly_different_windows(self):
        counters = [{'available': True, 'running_ns': 100, 'waiting_ns': 200, 'timeslices': 3},
                    {'available': True, 'running_ns': 110, 'waiting_ns': 500, 'timeslices': 4}]
        usage = [{'cpu_seconds': 1., 'voluntary_switches': 2, 'involuntary_switches': 3},
                 {'cpu_seconds': 1.0002, 'voluntary_switches': 2, 'involuntary_switches': 4}]
        with mock.patch.object(diag, 'worker_schedule', side_effect=counters), \
             mock.patch.object(diag, 'supervisor_usage', side_effect=usage):
            observation = diag.TimingObservation(123)
            observation.before_clock()
            value = observation.finish(.003)
        self.assertEqual(value['external_seconds'], .003)
        self.assertAlmostEqual(value['supervisor_timed_call']['cpu_seconds'], .0002)
        self.assertEqual(value['supervisor_timed_call']['involuntary_switches'], 1)
        self.assertEqual(value['worker_arm_and_call']['waiting_ns'], 300)
        self.assertTrue(value['worker_window_includes_arm'])
        self.assertEqual(value['score_source'], 'external_supervisor_wall_clock')

    def test_missing_host_thread_usage_does_not_fail_validation(self):
        with mock.patch.object(diag.resource, 'getrusage', side_effect=OSError('unsupported')):
            observation = diag.TimingObservation(None)
            observation.before_clock()
            value = observation.finish(.003)
        self.assertFalse(value['supervisor_timed_call']['available'])
        self.assertEqual(value['external_seconds'], .003)

    def test_counter_reset_is_unavailable_rather_than_negative_wait(self):
        self.assertFalse(diag.counter_difference({'x': 5}, {'x': 4}, ('x',))['available'])

    def test_scheduler_diagnostics_cannot_change_the_score_or_refusal(self):
        for slow in (False, True):
            pairs = [{'order': [i % 2, 1-i % 2], 'runs': {
                '0': {'seconds': 2. if slow and i < 4 else 1.},
                '1': {'seconds': 1.}}} for i in range(CONTROL_PAIRS)]
            before = summarize_identity(pairs)
            for pair in pairs:
                for value in pair['runs'].values():
                    value['cpu_timing_diagnostics'] = {'external_seconds': 0.,
                        'supervisor_timed_call': {'cpu_seconds': 999.},
                        'worker_arm_and_call': {'waiting_ns': 10**20}}
            self.assertEqual(summarize_identity(pairs), before)
            self.assertEqual(before['passed'], not slow)


if __name__ == '__main__':
    unittest.main()
