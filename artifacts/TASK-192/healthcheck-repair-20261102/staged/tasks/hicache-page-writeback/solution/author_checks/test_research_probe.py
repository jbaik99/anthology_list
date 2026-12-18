"""Offline orchestration/failure checks; simulated timings are never GPU evidence."""
import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "solution/qualification"))
import research_probe as probe


class ResearchProbeChecks(unittest.TestCase):
    def test_historical_research_uses_only_supported_forms(self):
        plans = probe.plans()
        self.assertEqual(len(plans), 7)
        for plan in plans.values():
            probe.q.validate_plan(plan)
        for slots in (1, 2):
            for rule in plans[f"staged_{slots}"]["rules"]:
                self.assertEqual(rule["execute"]["slots"], slots)

    def test_order_bias_cannot_hide_behind_overall_identity_median(self):
        pairs = [{"order": [i % 2, 1 - i % 2], "ratio": 1.1 if i % 2 else .9} for i in range(6)]
        self.assertFalse(probe.identity_summary(pairs)["stable"])
        for pair in pairs:
            pair["ratio"] = 1.01
        self.assertTrue(probe.identity_summary(pairs)["stable"])

    def test_partial_results_are_saved_without_qualification_claim(self):
        for error, status, code in ((probe.UnstableTiming("noise"), "timing_unstable", 5),
                                    (probe.q.BudgetIncomplete("time"), "incomplete_budget", 4)):
            with tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                with mock.patch.object(probe, "run", side_effect=error), \
                     mock.patch.object(probe.q, "SUBMISSION", root / "submission"), \
                     contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(probe.main(["--output", str(root / "logs")]), code)
                report = json.loads((root / "logs/research-report.json").read_text())
                self.assertEqual(report["status"], status)
                self.assertFalse(report.get("full_suite_qualified", False))
                self.assertIn(status, (root / "submission/summary.md").read_text())

    def test_complete_screen_checks_each_call_and_uses_actual_identity_module(self):
        made = []
        class CPUStandIn:
            def __init__(self, l, d, *args):
                self.l, self.d = l, d
                self.prepares = self.calls = self.inspections = 0
                self.entries = []
                made.append(self)
            def prepare(self, fixture):
                self.prepares += 1
            def timed_call(self, module, plan, pages):
                self.module = module
                self.entry = probe.q.select(plan, self.l, self.d, pages)["entry"]
                self.entries.append(self.entry)
                self.calls += 1
                return 0.01
            def inspect(self, fixture):
                self.inspections += 1
                if self.module and self.entry in probe.q.NEGATIVES:
                    raise probe.q.evaluate.InvalidSubmission("Destination mismatch: CPU stand-in")
                return {"copies": 0, "chunks": 1}
            def diagnostics(self):
                return {"device": "CPU test only"}
            def close(self):
                pass

        with tempfile.TemporaryDirectory() as temporary, contextlib.ExitStack() as stack:
            root = Path(temporary)
            q = probe.q
            stack.enter_context(mock.patch.object(q, "RUNTIME", TASK / "environment/workspace/runtime"))
            stack.enter_context(mock.patch.object(q.os, "geteuid", return_value=0))
            for name in ("preflight_memory", "toolchain_info", "hardware_info"):
                stack.enter_context(mock.patch.object(q.evaluate, name, return_value={}))
            stack.enter_context(mock.patch.object(q.host_receipt, "collect", return_value={}))
            stack.enter_context(mock.patch.object(q.evaluate, "Worker", CPUStandIn))
            stack.enter_context(mock.patch.object(q.evaluate, "compile_sources", return_value=root / "dummy.cubin"))
            stack.enter_context(mock.patch.object(q, "make_fixture",
                side_effect=lambda l, d, p, *args: SimpleNamespace(src_pages=list(range(p)))))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            args = SimpleNamespace(budget_seconds=1800, output=root)
            report = {"controls": [], "cases": [], "edges": [], "completed_pairs": 0}
            probe.run(args, report, lambda: None)
            self.assertEqual(len(report["controls"]), 5)
            self.assertEqual(len(report["cases"]), 3)
            self.assertEqual(len(report["edges"]), 12)
            for row in report["cases"]:
                self.assertEqual(len(row["identity"]), 6)
                for pair in row["identity"]:
                    self.assertEqual([pair["runs"][str(i)]["module"] for i in (0, 1)], [0, 1])
                for data in row["measurements"].values():
                    self.assertEqual(len(data["pairs"]), 4)
                    self.assertEqual(len(data["warmups"]), 1)
            self.assertEqual(sum(w.calls for w in made), 292)
            for worker in made:
                self.assertEqual(worker.prepares, worker.calls)
                self.assertEqual(worker.calls, worker.inspections)
