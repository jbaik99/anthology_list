"""CPU checks for probe sequencing, failure evidence, and the upload archive."""
import contextlib
import importlib.util
import io
import json
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "environment/workspace/runtime"))
from plan import InvalidSubmission


def load(name):
    spec = importlib.util.spec_from_file_location(name, TASK / "solution/qualification" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


probe = load("probe")
packager = load("package_probe")


class ProbeChecks(unittest.TestCase):
    def setUp(self):
        self.worker = mock.Mock()
        self.worker.timed_call.return_value = 0.001
        self.worker.inspect.return_value = {"copies": 0, "chunks": 1}
        self.fixture = mock.Mock(src_pages=[1, 2, 3, 4])

    def test_every_run_prepares_fresh_data_and_checks_the_output(self):
        result = probe.check_case(self.worker, self.fixture, "baseline", "candidate")
        self.assertEqual(self.worker.mock_calls, [
            mock.call.prepare(self.fixture), mock.call.timed_call(0, "baseline", 4),
            mock.call.inspect(self.fixture), mock.call.prepare(self.fixture),
            mock.call.timed_call(1, "candidate", 4), mock.call.inspect(self.fixture)])
        self.assertEqual([run["outcome"] for run in result], ["correct", "correct"])

    def test_control_requires_an_output_mismatch_not_an_unrelated_failure(self):
        self.worker.inspect.side_effect = [{}, InvalidSubmission("Destination mismatch: K/V=0, page=1")]
        result = probe.check_case(self.worker, self.fixture, {}, {}, invalid=True)
        self.assertEqual(result[-1]["outcome"], "rejected_output")
        self.worker.inspect.side_effect = [{}, InvalidSubmission("A guard was modified")]
        with self.assertRaises(InvalidSubmission):
            probe.check_case(self.worker, self.fixture, {}, {}, invalid=True)

    def test_incorrect_control_that_passes_is_a_probe_failure(self):
        with self.assertRaises(probe.ProbeFailure):
            probe.check_case(self.worker, self.fixture, {}, {}, invalid=True)

    def test_failed_probe_retains_evidence_in_captured_submission(self):
        with tempfile.TemporaryDirectory(prefix="hicache-probe-report-test-") as temporary:
            root = Path(temporary)
            with mock.patch.object(probe, "OUTPUT", root / "logs"), \
                 mock.patch.object(probe, "SUBMISSION", root / "submission"), \
                 mock.patch.object(probe, "run", side_effect=probe.ProbeFailure("HMM unsupported")), \
                 contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(probe.main(), 1)
            report = json.loads((root / "logs/probe-report.json").read_text())
            self.assertEqual(report["status"], "failed")
            self.assertIn("HMM unsupported", (root / "submission/summary.md").read_text())


class ArchiveChecks(unittest.TestCase):
    def test_headroom_route_runs_fixed_vector_comparison(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "headroom.zip"
            record = packager.package(TASK, destination, "headroom", direct_budget=4800)
            self.assertEqual(record["arguments"], "--comparison recovery --budget-seconds 4800")
            with zipfile.ZipFile(destination) as archive:
                baseline = archive.read(f"{TASK.name}/solution/baseline.sh")
                self.assertIn(b'qualification/transfer_probe.py" --comparison recovery --budget-seconds 4800', baseline)
                self.assertEqual(archive.read(f"{TASK.name}/solution/comparator/rows_experiment.cuh"),
                                 (TASK / "solution/comparator/rows_experiment.cuh").read_bytes())

    def test_direct_methods_route_preserves_repository_entrypoints_and_new_source(self):
        originals = {name: (TASK / "solution" / name).read_bytes() for name in ("baseline.sh", "solve.sh")}
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "direct.zip"
            record = packager.package(TASK, destination, "direct-methods", direct_budget=4800)
            self.assertEqual(record["arguments"], "--budget-seconds 4800")
            with zipfile.ZipFile(destination) as archive:
                baseline = archive.read(f"{TASK.name}/solution/baseline.sh")
                self.assertIn(b'qualification/transfer_probe.py" --budget-seconds 4800', baseline)
                self.assertEqual(archive.read(f"{TASK.name}/solution/comparator/direct_methods.cuh"),
                                 (TASK / "solution/comparator/direct_methods.cuh").read_bytes())
                subprocess.run(["bash", "-n"], input=baseline, check=True)
            for invalid in (0, 4801, True):
                with self.assertRaisesRegex(ValueError, "Direct-method budget"):
                    packager.package(TASK, Path(temporary) / "invalid.zip", "direct-methods", direct_budget=invalid)
        for name, content in originals.items():
            self.assertEqual((TASK / "solution" / name).read_bytes(), content)

    def test_qualification_package_records_an_explicit_bounded_duration(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "qualification.zip"
            record = packager.package(TASK, destination, "qualification", qualification_budget=3000)
            self.assertEqual(record["arguments"], "--budget-seconds 3000")
            with zipfile.ZipFile(destination) as archive:
                baseline = archive.read(f"{TASK.name}/solution/baseline.sh")
                self.assertIn(b'qualification/qualify.py" --budget-seconds 3000', baseline)
            with self.assertRaises(ValueError):
                packager.package(TASK, Path(temporary) / "invalid.zip", "qualification", qualification_budget=0)

    def test_zip_has_explicit_overrides_and_keeps_executable_entrypoints(self):
        original = (TASK / "solution/baseline.sh").read_bytes()
        with tempfile.TemporaryDirectory(prefix="hicache-probe-zip-test-") as temporary:
            destination = Path(temporary) / "probe.zip"
            record = packager.package(TASK, destination)
            changed = [name for name, info in record["files"].items()
                       if info["source_sha256"] != info["packaged_sha256"]]
            self.assertEqual(changed, ["solution/baseline.sh", "solution/solve.sh"])
            self.assertLess(record["zip_bytes"], 256 * 1024 * 1024)
            with zipfile.ZipFile(destination) as archive:
                self.assertIsNone(archive.testzip())
                self.assertIn("hicache-page-writeback/task.toml", archive.namelist())
                for relative in ("solution/solve.sh", "solution/baseline.sh",
                                 "tests/test.sh", "environment/workspace/validation/val.sh"):
                    self.assertTrue((archive.getinfo(f"{TASK.name}/{relative}").external_attr >> 16) & 0o111)
                baseline = archive.read(f"{TASK.name}/solution/baseline.sh")
                self.assertTrue(baseline.startswith(original))
                self.assertIn(b'qualification/probe.py', baseline)
                solver = archive.read(f"{TASK.name}/solution/solve.sh")
                self.assertNotIn(b'HICACHE_AUTHOR_QUALIFY', solver)
                subprocess.run(["bash", "-n"], input=solver, check=True)
                for name in archive.namelist():
                    self.assertNotIn("..", Path(name).parts)
                    self.assertNotIn(".git", Path(name).parts)
            with self.assertRaises(ValueError):
                packager.package(TASK, destination)
        self.assertEqual((TASK / "solution/baseline.sh").read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
