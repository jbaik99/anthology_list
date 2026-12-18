"""Offline checks of the fixed survey, selection rules and report acceptance."""
import copy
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
import qualify
import analyze_qualification
from plan import select


class Qualification(unittest.TestCase):
    def survey(self):
        plans = qualify.profiles()
        records = {}
        for l, d, p, mode, measured in qualify.cases():
            if measured:
                records[qualify.case_key((l, d, p, mode))] = {
                    name: {"ratios": [1 + index / 100, 1 + index / 100]}
                    for index, name in enumerate(plans)}
        return plans, records

    def test_all_predeclared_plans_fit_all_shapes_without_mutating_starter(self):
        plans = qualify.profiles()
        self.assertEqual(sum(n.startswith("direct-") for n in plans), 16)
        self.assertEqual(sum(n.startswith("staged-") for n in plans), 4)
        self.assertEqual(sum(n.startswith("vector-") for n in plans), 2)
        self.assertEqual(sum(n.startswith("warp-") for n in plans), 8)
        self.assertEqual(len(plans), 30)
        for l, d, p in qualify.GEOMETRIES:
            for plan in plans.values():
                selected = select(plan, l, d, p)
                if selected["form"] == "staged":
                    self.assertLessEqual(2 * selected["slots"] * selected["chunk_pages"] * 64 * l * d * 2, 256 << 20)

    def test_selection_is_geometry_only_and_frozen_before_confirmation(self):
        plans, records = self.survey()
        before = copy.deepcopy((plans, records))
        baseline, confirmations, _ = qualify.select_plans(records, plans)
        self.assertEqual((plans, records), before)
        self.assertEqual(baseline["rules"], [])
        self.assertEqual(baseline["default"]["entry"], "writeback")
        for plan in confirmations.values():
            for rule in plan["rules"]:
                self.assertEqual(set(rule["when"]), {"L", "D", "pages"})
        self.assertEqual(confirmations["optimized_combo"]["rules"][0]["execute"]["entry"], "gather_warp")
        self.assertEqual(confirmations["simple_combo"]["rules"][0]["execute"]["entry"], "direct_vector")

    def test_second_host_uses_identical_fixed_global_baseline(self):
        plans, records = self.survey()
        fixed = qualify.direct(32, 128)
        baseline, confirmations, _ = qualify.select_plans(records, plans, fixed)
        self.assertEqual(baseline, fixed)
        self.assertEqual(confirmations["identity"], fixed)

    def test_deduplication_only_aliases_identical_selected_commands(self):
        plans = qualify.profiles()
        for shape in qualify.GEOMETRIES:
            groups = qualify.execution_groups(plans, shape)
            self.assertEqual(sorted(n for group in groups for n in group), sorted(plans))
            signatures = []
            for names in groups:
                executions = [select(plans[name], *shape) for name in names]
                self.assertTrue(all(x == executions[0] for x in executions))
                signatures.append(json.dumps(executions[0], sort_keys=True))
            self.assertEqual(len(signatures), len(set(signatures)))
        self.assertLess(len(qualify.execution_groups(plans, (16, 256, 4))), len(plans))
        identical = {"identity": qualify.direct(32, 256), "launch_only": qualify.direct(32, 256)}
        self.assertEqual(len(qualify.execution_groups(identical, (16, 256, 4), separate=("identity",))), 2)

    def test_every_comparison_kernel_gets_real_edge_coverage(self):
        plans = qualify.kernel_edge_plans(qualify.profiles())
        self.assertEqual(len(plans), 8)
        entries = {plan["default"]["entry"] for plan in plans.values()}
        self.assertEqual(entries, {"writeback", "direct_vector", "direct_warp_cg", "direct_warp_wt", "gather", "gather_warp"})
        for plan in plans.values():
            for l, d, p, _, measured in qualify.cases():
                if not measured:
                    self.assertEqual(select(plan, l, d, p), plan["default"])

    def test_partial_survey_cannot_produce_a_qualified_plan(self):
        plans, records = self.survey()
        records.pop(next(iter(records)))
        with self.assertRaises(ValueError):
            qualify.select_plans(records, plans)

    def test_frozen_direct_and_staged_kernels_get_full_confirmation_edges(self):
        plans = {"new": qualify.direct(128, 128, "direct_striped8"),
                 "staged": {"version": 1, "rules": [], "default": {"form": "staged",
                    "entry": "gather_warp", "slots": 2, "chunk_pages": 8,
                    "blocks": 128, "threads": 256}}}
        edges = qualify.kernel_edge_plans(plans)
        self.assertEqual(len(edges), 2)
        entries = {plan["default"]["entry"]: plan["default"] for plan in edges.values()}
        self.assertEqual(entries["gather_warp"]["chunk_pages"], 2)

    def test_budget_stop_retains_partial_evidence_without_claiming_completion(self):
        def partial(args, report, publish):
            report["controls"].append({"name": "no_copy", "rejected": "Destination mismatch"})
            raise qualify.BudgetIncomplete("bounded test stop")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with mock.patch.object(qualify, "run", side_effect=partial), \
                 mock.patch.object(qualify, "SUBMISSION", root / "submission"), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(qualify.main(["--output", str(root / "output")]), 4)
            report = json.loads((root / "output/qualification.json").read_text())
            self.assertEqual(report["status"], "incomplete_budget")
            self.assertEqual(len(report["controls"]), 1)
            self.assertIn("incomplete_budget", (root / "submission/summary.md").read_text())

    def test_analysis_requires_complete_comparable_distinct_hosts(self):
        plans, survey = self.survey()
        baseline, confirmations, _ = qualify.select_plans(survey, plans)
        report = {"status": "completed", "edge_cases_passed": True, "kernel_edge_cases_passed": True,
                  "runtime_sha256": "test-runtime", "combined_source_sha256": "test-kernel",
                  "controls": [{"name": n, "rejected": "Destination mismatch"} for n in qualify.NEGATIVES],
                  "chosen_baseline": baseline, "confirmation_plans": confirmations,
                  "confirm_pairs": 5, "survey": survey, "confirmation": {}, "target_speedup": 1.20,
                  "node": {"cpu": "processor: 0\nmodel name: test CPU\n", "numa_nodes": "0-1"},
                  "placement": {"first": {"device": "test GPU"}}, "contiguous_copy": {}}
        for key in survey:
            report["confirmation"][key] = {}
            for name in confirmations:
                ratios = [0.999, 1, 1.001, 1, 1] if name == "identity" else [1.3 if name == "optimized_combo" else 1.1] * 5
                report["confirmation"][key][name] = {"ratios": ratios,
                    "pairs": [{"runs": {"0": {"seconds": ratio * 0.01}, "1": {"seconds": 0.01}}}
                              for ratio in ratios]}
        other = copy.deepcopy(report)
        other["node"]["numa_nodes"] = "0-3"
        result = analyze_qualification.analyze([report, other])
        self.assertTrue(result["headroom_demonstrated"])
        report["target_speedup"] = other["target_speedup"] = 1.40
        below_prior = analyze_qualification.analyze([report, other])
        self.assertTrue(below_prior["headroom_demonstrated"])
        self.assertFalse(any(h["initial_target_attained"] for h in below_prior["hosts"]))
        losing = copy.deepcopy([report, other])
        for node in losing:
            for row in node["confirmation"].values():
                for name, ratio in (("simple_combo", .8), ("optimized_combo", .99)):
                    row[name]["ratios"] = [ratio] * 5
                    for pair in row[name]["pairs"]:
                        pair["runs"]["0"]["seconds"] = ratio * .01
        self.assertFalse(analyze_qualification.analyze(losing)["headroom_demonstrated"])
        report["target_speedup"] = other["target_speedup"] = 1.20
        del other["survey"]
        other["survey_reused_from_frozen_plans"] = True
        self.assertTrue(analyze_qualification.analyze([report, other])["headroom_demonstrated"])
        with self.assertRaises(ValueError):
            analyze_qualification.analyze([report, report])
        other["status"] = "incomplete_budget"
        with self.assertRaises(ValueError):
            analyze_qualification.analyze([report, other])
        other["status"] = "completed"
        other["confirmation_plans"]["identity"]["default"]["blocks"] += 1
        with self.assertRaises(ValueError):
            analyze_qualification.analyze([report, other])

    def test_entire_batch_orchestrates_controls_survey_identity_and_confirmation(self):
        made = []
        class CPUStandIn:
            def __init__(self, l, d, baseline, candidate, *args):
                self.l, self.d = l, d
                self.baseline, self.candidate = baseline, candidate
                self.prepared = self.calls = self.inspected = 0
                made.append(self)
            def prepare(self, fixture):
                self.prepared += 1
                self.fixture = fixture
            def timed_call(self, module, plan, pages):
                self.calls += 1
                self.module = module
                self.entry = select(plan, self.l, self.d, pages)["entry"]
                return 0.01
            def inspect(self, fixture):
                self.inspected += 1
                if self.module and self.entry in qualify.NEGATIVES:
                    raise qualify.evaluate.InvalidSubmission("Destination mismatch: test stand-in")
                return {"copies": 0, "chunks": 1}
            def diagnostics(self):
                return {"device": "CPU orchestration stand-in", "ipc_roundtrip_seconds": [0.00001]}
            def link_reference(self, pages):
                return {"payload_bytes": 2 * pages * 64 * self.l * self.d * 2, "seconds": [0.01] * 5}
            def close(self):
                pass

        with tempfile.TemporaryDirectory() as temporary, contextlib.ExitStack() as stack:
            root = Path(temporary)
            stack.enter_context(mock.patch.object(qualify, "RUNTIME", TASK / "environment/workspace/runtime"))
            stack.enter_context(mock.patch.object(qualify.os, "geteuid", return_value=0))
            stack.enter_context(mock.patch.object(qualify.evaluate, "preflight_memory", return_value=[]))
            stack.enter_context(mock.patch.object(qualify.evaluate, "toolchain_info", return_value={}))
            stack.enter_context(mock.patch.object(qualify.evaluate, "hardware_info", return_value={}))
            stack.enter_context(mock.patch.object(qualify.host_receipt, "collect", return_value={}))
            stack.enter_context(mock.patch.object(qualify.evaluate, "Worker", CPUStandIn))
            stack.enter_context(mock.patch.object(qualify.evaluate, "compile_sources",
                side_effect=lambda files, directory, settings, name: directory / "module.cubin"))
            stack.enter_context(mock.patch.object(qualify, "make_fixture",
                side_effect=lambda l, d, p, *args: SimpleNamespace(src_pages=list(range(p)))))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            args = SimpleNamespace(output=root, seed=123, budget_seconds=6600,
                screen_pairs=1, confirm_pairs=3, fixed_plan=None, fixed_confirmations=None)
            report = {"controls": []}
            qualify.run(args, report, lambda: None)
            self.assertEqual(len(report["controls"]), 5)
            self.assertEqual(len(report["survey"]), 24)
            self.assertEqual(len(report["confirmation"]), 24)
            self.assertTrue(report["edge_cases_passed"])
            self.assertTrue(report["kernel_edge_cases_passed"])
            self.assertEqual(set(report["summary"]), set(report["confirmation_plans"]))
            row = report["survey"]["16/256/4/contiguous"]
            self.assertEqual(row["staged-1-256"]["same_execution_as"], "staged-1-32")
            self.assertEqual(row["staged-1-256"]["pairs"], row["staged-1-32"]["pairs"])
            for row in report["confirmation"].values():
                for name, records in row.items():
                    for pair in records["pairs"]:
                        self.assertEqual(pair["runs"]["0"]["module"], 0)
                        self.assertEqual(pair["runs"]["1"]["module"], 1)
            for worker in made:
                self.assertEqual(worker.prepared, worker.calls)
                self.assertEqual(worker.calls, worker.inspected)

            args.fixed_plan = report["chosen_baseline"]
            args.fixed_confirmations = report["confirmation_plans"]
            second = {"controls": []}
            made.clear()
            qualify.run(args, second, lambda: None)
            self.assertNotIn("survey", second)
            self.assertTrue(second["survey_reused_from_frozen_plans"])
            self.assertEqual(second["confirmation_plans"], report["confirmation_plans"])
            self.assertEqual(len(second["contiguous_copy"]), 8)
            self.assertTrue(second["edge_cases_passed"])
            for worker in made:
                self.assertEqual(worker.prepared, worker.calls)
                self.assertEqual(worker.calls, worker.inspected)

    def test_actual_optimized_indexing_matches_copy_oracle_on_cpu(self):
        with tempfile.TemporaryDirectory() as temporary:
            binary = Path(temporary) / "warp-index-test"
            compiled = subprocess.run(["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror",
                "-Wno-unknown-pragmas", "-I", str(TASK / "environment/workspace"),
                str(TASK / "solution/author_checks/warp_index_test.cpp"), "-o", str(binary)],
                capture_output=True, text=True, timeout=120)
            self.assertEqual(compiled.returncode, 0, compiled.stdout + compiled.stderr)
            checked = subprocess.run([str(binary)], capture_output=True, text=True, timeout=60)
            self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
            self.assertIn("12 specialized shapes, fallback, single and empty", checked.stdout)


if __name__ == "__main__":
    unittest.main()
