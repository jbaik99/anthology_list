"""CPU checks for timing-order controls; no GPU timings are fabricated."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "solution/qualification"))
from timing_probe import checked_pair, select_workload, summarize
from package_probe import package


class TimingChecks(unittest.TestCase):
    def test_focused_run_retains_large_case_seed_index_and_full_pair_counts(self):
        indices, profiles = select_workload("large", "staged_warmed")
        self.assertEqual(indices, (1,))
        self.assertEqual(profiles, (("staged_warmed", 2, 6),))
        self.assertEqual(len(indices) * sum(2 * (w + p) for _, w, p in profiles), 16)

    def test_pair_reverses_order_but_keeps_ratio_direction_and_fresh_checks(self):
        worker = mock.Mock()
        worker.timed_call.side_effect = lambda module, *args: 0.002 if module == 0 else 0.001
        worker.inspect.return_value = {"copies": 0, "chunks": 1}
        fixture = mock.Mock(src_pages=[0])
        for index in (0, 1):
            worker.reset_mock()
            result = checked_pair(worker, fixture, "baseline", "candidate", index)
            order = (0, 1) if index == 0 else (1, 0)
            expected = []
            for module in order:
                expected.extend([mock.call.prepare(fixture),
                    mock.call.timed_call(module, "candidate" if module else "baseline", 1),
                    mock.call.inspect(fixture)])
            self.assertEqual(worker.mock_calls, expected)
            self.assertEqual(result["ratio"], 2.0)
            self.assertEqual(result["order"], list(order))
            for run in result["runs"].values():
                self.assertGreaterEqual(run["prepare_seconds"], 0)
                self.assertGreaterEqual(run["inspect_seconds"], 0)

    def test_summary_separates_order_effect_from_overall_median(self):
        pairs = [
            {"order": [0, 1], "ratio": 2, "runs": {"0": {"seconds": 0.002}, "1": {"seconds": 0.001}}},
            {"order": [1, 0], "ratio": 0.5, "runs": {"0": {"seconds": 0.001}, "1": {"seconds": 0.002}}},
        ]
        result = summarize(pairs)
        self.assertEqual(result["paired_ratio_median"], 1.25)
        self.assertEqual(result["baseline_first_ratio_median"], 2)
        self.assertEqual(result["candidate_first_ratio_median"], 0.5)
        self.assertEqual(result["baseline_median_ms"], 1.5)

    def test_timing_package_selects_the_new_entrypoint_only_in_zip(self):
        original = (TASK / "solution/baseline.sh").read_bytes()
        with tempfile.TemporaryDirectory(prefix="hicache-timing-zip-test-") as temporary:
            destination = Path(temporary) / "timing.zip"
            manifest = package(TASK, destination, probe="timing")
            self.assertEqual(manifest["probe"], "timing")
            with zipfile.ZipFile(destination) as archive:
                script = archive.read(f"{TASK.name}/solution/baseline.sh")
                self.assertIn(b'qualification/timing_probe.py', script)
                self.assertTrue(script.startswith(original))
        self.assertEqual((TASK / "solution/baseline.sh").read_bytes(), original)

    def test_focused_archive_wires_only_the_missing_profile(self):
        with tempfile.TemporaryDirectory(prefix="hicache-focused-zip-test-") as temporary:
            destination = Path(temporary) / "focused.zip"
            manifest = package(TASK, destination, probe="timing-large-staged")
            self.assertEqual(manifest["arguments"], "--case large --profile staged_warmed")
            with zipfile.ZipFile(destination) as archive:
                script = archive.read(f"{TASK.name}/solution/baseline.sh")
                self.assertIn(b'qualification/timing_probe.py" --case large --profile staged_warmed\n', script)


if __name__ == "__main__":
    unittest.main()
