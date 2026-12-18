"""CPU bulk work must finish before timing and retain every byte check."""
import os
from pathlib import Path
import sys
import threading
import unittest
from unittest import mock

import numpy as np

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / 'environment/workspace/runtime'))
import evaluate
from cpu_bulk import BulkCPU, bulk_cpus
from transport import BulkTransport


class BulkChecks(unittest.TestCase):
    def pool(self):
        pool = BulkCPU(sorted(os.sched_getaffinity(0))[:2])
        self.addCleanup(pool.close)
        return pool

    def test_core_selection_excludes_timing_cores_and_their_siblings(self):
        with mock.patch('cpu_bulk.core_key', side_effect=lambda cpu: cpu // 2):
            self.assertEqual(bulk_cpus(range(16), (0, 2)), [4, 6, 8, 10])
            self.assertEqual(bulk_cpus(range(4), (0, 2)), [])
            self.assertEqual(bulk_cpus(range(16), (0, 2), 0), [])

    def test_copy_refreshes_same_fixture_and_preserves_guards(self):
        pool = self.pool()
        arrays = [np.arange(4096, dtype=np.uint16) + i for i in range(4)]
        fixture = mock.Mock(sources=arrays[:2], initial=arrays[2:])
        transport = BulkTransport(arrays[0].nbytes)
        self.addCleanup(transport.close)
        transport.bulk = pool
        for delta in (0, 17):
            arrays[3][:] += delta
            transport.load(fixture)
            actual = np.frombuffer(transport.input, dtype=np.uint16).copy()
            np.testing.assert_array_equal(actual, np.concatenate(arrays))
            pool.assert_idle()
        destination = np.full(4098, 0xabcd, dtype=np.uint16)
        pool.copy_ranges([(destination.ctypes.data + 2, arrays[0].ctypes.data, arrays[0].nbytes)])
        np.testing.assert_array_equal(destination[1:-1], arrays[0])
        self.assertEqual((destination[0], destination[-1]), (0xabcd, 0xabcd))

    def test_full_comparisons_detect_first_middle_last_and_bad_shape(self):
        pool = self.pool()
        expected = [np.arange(8192, dtype=np.uint16) + i for i in range(4)]
        for pair in range(4):
            for position in (0, 4096, 8191):
                actual = [array.copy() for array in expected]
                actual[pair][position] ^= np.uint16(1)
                self.assertEqual(pool.equal_pairs(zip(actual, expected)),
                                 [i != pair for i in range(4)])
        with self.assertRaises(ValueError):
            pool.equal_pairs([(expected[0][::2], expected[0])])
        pool.assert_idle()
        self.assertEqual(pool.equal_pairs(zip(expected, expected)), [True] * 4)

    def test_exception_joins_other_checks_before_releasing_buffers(self):
        pool = self.pool()
        entered, release, finished = threading.Event(), threading.Event(), threading.Event()
        errors = []
        def operation(value):
            if value == 0:
                raise ValueError('deliberate check failure')
            entered.set()
            if not release.wait(5):
                raise RuntimeError('test release missing')
            finished.set()
        def run():
            try:
                pool._run(operation, [0, 1])
            except Exception as error:
                errors.append(error)
        runner = threading.Thread(target=run)
        runner.start()
        try:
            self.assertTrue(entered.wait(5))
            self.assertTrue(runner.is_alive())
            with self.assertRaises(RuntimeError):
                pool.assert_idle()
            worker = object.__new__(evaluate.Worker)
            worker.bulk = pool
            worker.send = mock.Mock()
            with self.assertRaisesRegex(RuntimeError, 'overlaps'):
                worker.timed_protocol(b'RUN\n', True)
            worker.send.assert_not_called()
        finally:
            release.set()
            runner.join(5)
        self.assertFalse(runner.is_alive())
        self.assertTrue(finished.is_set())
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], ValueError)
        pool.assert_idle()

    def test_serial_fallback_keeps_all_checks(self):
        pool = BulkCPU([])
        self.addCleanup(pool.close)
        a = np.arange(1024, dtype=np.uint16)
        b = a.copy()
        b[-1] ^= np.uint16(1)
        self.assertEqual(pool.equal_pairs([(a, a), (a, b)]), [True, False])
        self.assertEqual(pool.diagnostics()['workers'], 0)
        pool.assert_idle()


if __name__ == '__main__':
    unittest.main()
