"""CPU regression checks for evidence retained before GPU admission."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "solution/qualification"))
import host_receipt
import qualify


class HostReceipt(unittest.TestCase):
    def test_exact_read_errors_and_no_symlink_following(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "version"
            target.write_text("610.57.04\n")
            self.assertEqual(host_receipt.read_identity(target)["content"], "610.57.04\n")
            self.assertEqual(host_receipt.read_identity(root / "missing")["error_name"], "ENOENT")
            link = root / "link"
            link.symlink_to(target)
            self.assertEqual(host_receipt.read_identity(link)["error_name"], "ELOOP")

    def test_child_source_runs_without_access_to_solution_directory(self):
        import os
        child = SimpleNamespace(child_environment=lambda: dict(os.environ), child_limits=lambda: None)
        result = host_receipt.collect(child)
        self.assertIn("paths", result["supervisor"])
        self.assertIn("paths", result["worker"])
        self.assertEqual(set(result["worker"]["paths"]), set(host_receipt.PATHS))

    def test_unsupported_keeps_evidence_and_returns_78(self):
        def unsupported(args, report, publish):
            report["host_access"] = {"worker": {"errno": 13}}
            raise qualify.evaluate.EnvironmentUnsupported("driver identity unavailable")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with mock.patch.object(qualify, "run", side_effect=unsupported), \
                 mock.patch.object(qualify, "SUBMISSION", root / "submission"), \
                 contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(qualify.main(["--output", str(root / "output")]), 78)
            report = json.loads((root / "output/qualification.json").read_text())
            self.assertEqual(report["status"], "environment_unsupported")
            self.assertEqual(report["host_access"]["worker"]["errno"], 13)
            self.assertEqual(report["controls"], [])

    def test_solver_always_packages_only_baseline(self):
        import os
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "baseline.sh").write_text('echo baseline\n')
            solver = root / "solve.sh"
            solver.write_text((TASK / "solution/solve.sh").read_text())
            for flag in ("0", "1", "invalid"):
                result = subprocess.run(["bash", str(solver)], capture_output=True, text=True,
                    env={**os.environ, **{name: flag for name in
                        ("HICACHE_AUTHOR_QUALIFY", "HICACHE_AUTHOR_TRANSFER", "HICACHE_AUTHOR_RESEARCH")}})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, "baseline\n")
