"""CPU checks of installation and startup hardware admission orchestration."""
import contextlib
import ctypes
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import sys
import unittest
from unittest import mock

TASK = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "hicache_setup_check", TASK / "environment/workspace/runtime/setup_check.py")
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class SetupCheck(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.worker = self.root / "worker"
        self.worker.write_text("installed runtime")
        self.worker.chmod(0o755)
        self.interface = self.root / "writeback_abi.cuh"
        self.interface.write_text("installed interface")

    def test_installed_files_pass_without_cuda_or_pcie_discovery(self):
        with mock.patch.object(ctypes, "CDLL", side_effect=AssertionError("CUDA in healthcheck")), \
             mock.patch.object(Path, "read_text", side_effect=AssertionError("PCIe in healthcheck")):
            receipt = setup.check_installation(self.worker, self.interface)
        self.assertEqual(receipt, {"worker": str(self.worker), "interface": str(self.interface)})

    def test_missing_worker_is_a_real_installation_error(self):
        with self.assertRaisesRegex(RuntimeError, "executable GPU worker"):
            setup.check_installation(self.root / "missing", self.interface)

    def test_nonexecutable_worker_is_a_real_installation_error(self):
        self.worker.chmod(0o644)
        with self.assertRaisesRegex(RuntimeError, "executable GPU worker"):
            setup.check_installation(self.worker, self.interface)

    def test_missing_interface_is_a_real_installation_error(self):
        with self.assertRaisesRegex(RuntimeError, "write-back interface"):
            setup.check_installation(self.worker, self.root / "missing.cuh")

    def test_main_reports_setup_errors_without_calling_them_host_rejections(self):
        error = io.StringIO()
        with mock.patch.object(setup, "check_installation", side_effect=RuntimeError("missing worker")), \
             contextlib.redirect_stderr(error):
            self.assertEqual(setup.main(), 1)
        self.assertEqual(json.loads(error.getvalue()),
                         {"status": "setup_error", "reason": "missing worker"})

    def test_incompatible_hardware_cannot_start_a_ready_agent_session(self):
        errors = io.StringIO()
        with mock.patch.object(setup, "check_installation", return_value={}), \
             mock.patch.object(setup, "check_hardware", side_effect=setup.HardwareUnsupported("Gen4 x16")), \
             contextlib.redirect_stderr(errors):
            self.assertEqual(setup.main(), 78)
        self.assertEqual(json.loads(errors.getvalue()),
                         {"status": "environment_unsupported", "reason": "Gen4 x16"})

    def test_ready_requires_successful_hardware_admission(self):
        output = io.StringIO()
        with mock.patch.object(setup, "check_installation", return_value={"worker": "CPU-test"}), \
             mock.patch.object(setup, "check_hardware", return_value={"checks": "CPU-test"}) as hardware, \
             contextlib.redirect_stdout(output):
            self.assertEqual(setup.main(), 0)
        hardware.assert_called_once_with()
        self.assertEqual(json.loads(output.getvalue())["hardware"], {"checks": "CPU-test"})

    def test_missing_installation_does_not_launch_hardware_work(self):
        with mock.patch.object(setup, "check_installation", side_effect=RuntimeError("missing worker")), \
             mock.patch.object(setup, "check_hardware") as hardware, \
             contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(setup.main(), 1)
        hardware.assert_not_called()

    def test_probe_failure_is_not_reported_ready_or_given_a_score(self):
        errors = io.StringIO()
        with mock.patch.object(setup, "check_installation", return_value={}), \
             mock.patch.object(setup, "check_hardware", side_effect=RuntimeError("memory guard failed")), \
             mock.patch.object(Path, "write_text", side_effect=AssertionError("Startup wrote a result")), \
             contextlib.redirect_stderr(errors):
            self.assertEqual(setup.main(), 1)
        self.assertEqual(json.loads(errors.getvalue())["status"], "setup_error")

    def test_hardware_check_uses_the_shared_strict_admission_before_any_candidate(self):
        sys.path.insert(0, str(TASK / "environment/workspace/runtime"))
        import evaluate
        checks = [{"probe": kind, "outcome": "CPU-test", "pcie_link": {"speed": "32.0 GT/s PCIe"},
                   "guard_log": "CPU-test"} for kind in
                  ("mapped", "stack-read", "stack-write", "heap-read", "heap-write",
                   "mmap-read", "mmap-write", "mapped")]
        def preflight(directory, deadline):
            self.assertEqual(directory.stat().st_mode & 0o777, 0o711)
            self.assertEqual(deadline, 190)
            return checks
        with mock.patch.object(evaluate, "preflight_memory", side_effect=preflight) as probe, \
             mock.patch.object(evaluate, "compile_sources", side_effect=AssertionError("Candidate during startup")), \
             mock.patch.object(setup.time, "monotonic", return_value=100):
            receipt = setup.check_hardware()
        probe.assert_called_once()
        self.assertEqual(len(receipt["checks"]), 8)
        self.assertNotIn("guard_log", receipt["checks"][0])

    def test_preflight_hardware_refusal_preserves_its_reason(self):
        sys.path.insert(0, str(TASK / "environment/workspace/runtime"))
        import evaluate
        with mock.patch.object(evaluate, "preflight_memory",
                               side_effect=evaluate.EnvironmentUnsupported("Gen4 x16")):
            with self.assertRaisesRegex(setup.HardwareUnsupported, "Gen4 x16"):
                setup.check_hardware()


if __name__ == "__main__":
    unittest.main()
