"""CPU checks of installation health, without GPU discovery or link gating."""
import contextlib
import ctypes
import importlib.util
import io
import json
from pathlib import Path
import tempfile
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


if __name__ == "__main__":
    unittest.main()
