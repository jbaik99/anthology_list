import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "solution/qualification"))
sys.path.insert(0, str(TASK / "environment/workspace/runtime"))
import recovery_probe
from package_probe import package
from plan import validate_plan, select


class RecoveryChecks(unittest.TestCase):
    def test_simple_plans_are_realizable_without_changing_the_starter(self):
        direct = json.loads((TASK / "environment/workspace/starter/plan.json").read_text())
        staged = json.loads((TASK / "solution/comparator/plan.json").read_text())
        before = copy.deepcopy((direct, staged))
        profiles = recovery_probe.scout_plans(direct, staged)
        self.assertEqual((direct, staged), before)
        self.assertEqual(len(profiles), 5)
        for name, plan in profiles:
            validate_plan(plan)
            for l, d, p, _ in recovery_probe.TIMING_CASES:
                select(plan, l, d, p)
        self.assertEqual({p["default"].get("slots") for _, p in profiles}, {None, 1, 2})

    def test_budget_stop_preserves_evidence_and_does_not_claim_completion(self):
        def partial(report):
            report["controls"].append({"name": "no_copy", "outcome": "rejected"})
            raise recovery_probe.BudgetIncomplete("insufficient time for next checked pair")

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with mock.patch.object(recovery_probe, "OUTPUT", root / "logs"), \
                 mock.patch.object(recovery_probe, "SUBMISSION", root / "submission"), \
                 mock.patch.object(recovery_probe, "run", side_effect=partial), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(recovery_probe.main(), 4)
            result = json.loads((root / "logs/recovery-report.json").read_text())
            self.assertEqual(result["status"], "incomplete_budget")
            self.assertEqual(result["controls"][0]["name"], "no_copy")
            self.assertIn("incomplete_budget", (root / "submission/summary.md").read_text())

    def test_recovery_zip_runs_the_integrated_entrypoint(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "recovery.zip"
            manifest = package(TASK, destination, probe="recovery")
            self.assertEqual(manifest["probe"], "recovery")
            with zipfile.ZipFile(destination) as archive:
                self.assertIsNone(archive.testzip())
                entry = archive.read(f"{TASK.name}/solution/baseline.sh")
                self.assertIn(b'qualification/recovery_probe.py', entry)
                self.assertNotIn(b'qualification/timing_probe.py', entry)


if __name__ == "__main__":
    unittest.main()
