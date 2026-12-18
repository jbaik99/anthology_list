"""Author selection/coverage tests. All simulated times are CPU test data only."""
import contextlib
import copy
import hashlib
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
import transfer_probe as probe


def records(shapes, ratios, pairs):
    output = {}
    for shape in shapes:
        output[probe.q.case_key(shape)] = {}
        for name, ratio in ratios.items():
            output[probe.q.case_key(shape)][name] = {
                "ratios": [ratio] * pairs,
                "pairs": [{"ratio": ratio, "order": [i % 2, 1 - i % 2],
                           "runs": {"0": {"seconds": .01}, "1": {"seconds": .01 / ratio}}}
                          for i in range(pairs)]}
    return output


class TransferPlans(unittest.TestCase):
    def test_historical_warp_kernel_and_launch_chunk_settings_are_preserved(self):
        reference = json.loads((TASK / "solution/provenance/staged_warp_83679cd.json").read_text())
        source = TASK / "solution/comparator/warp_vector.cuh"
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), reference["kernel_sha256"])
        current = probe.plans()
        self.assertEqual(len(current), 12)
        for slots in (1, 2):
            old = reference["individual_plans"][str(slots)]
            restored = current[f"staged_warp_{slots}"]
            for shape in reference["measured_shapes"]:
                expected = dict(probe.q.select(old, *shape[:3]))
                self.assertEqual(expected.pop("copy_mode"), "individual")
                self.assertEqual(probe.q.select(restored, *shape[:3]), expected)
            self.assertNotEqual(restored, current[f"staged_{slots}"])

    def test_plans_work_beyond_named_geometries_and_respect_scratch(self):
        for plan in probe.plans().values():
            probe.q.validate_plan(plan)
            for l in (1, 7, 24, 48, 64):
                for d in (256, 768, 1536, 2048):
                    for p in (0, 1, 5, 27, 128):
                        e = probe.q.select(plan, l, d, p)
                        if e["form"] == "staged":
                            self.assertLessEqual(2 * e["slots"] * e["chunk_pages"] * 64 * l * d * 2, 256 << 20)
                            self.assertLessEqual(e["chunk_pages"], p or 1)

    def test_chunk_size_options_are_exclusive(self):
        p = probe.staged(2)
        p["default"]["chunk_pages"] = 2
        with self.assertRaises(probe.q.evaluate.InvalidSubmission):
            probe.q.validate_plan(p)

    def test_worker_protocol_supports_only_direct_and_request_order_staged(self):
        worker = probe.q.evaluate.Worker.__new__(probe.q.evaluate.Worker)
        worker.l, worker.d = 64, 1024
        worker.timed_protocol = mock.Mock(return_value=.001)
        for recipe, form in ((probe.staged(2), 1), (probe.q.direct(32, 128, probe.NEW_ENTRIES[0]), 0)):
            worker.timed_call(1, recipe, 64)
            command = worker.timed_protocol.call_args.args[0].decode().split()
            self.assertEqual(int(command[2]), form)
            self.assertEqual(command[7], recipe["default"]["entry"])


class Selection(unittest.TestCase):
    def test_fixed_recovery_requires_both_complete_matrices_and_does_not_qualify(self):
        plans = probe.recovery_plans()
        self.assertEqual(set(plans), {"identity", "vector_128", "reference_subwarp8",
                                      "reference_rows16", "staged_warp_2", "direct_shared_pipeline"})
        self.assertEqual(probe.q.select(plans["reference_rows16"], 64, 1024, 64),
                         probe.q.select(plans["reference_subwarp8"], 64, 1024, 64))
        self.assertEqual(probe.q.select(plans["reference_rows16"], 16, 256, 1)["entry"], "direct_layer_rows16")
        ratios = {name: 1.3 for name in plans}
        initial = records(probe.PERFORMANCE, ratios, probe.RECOVERY_PAIRS)
        confirmation = records(probe.PERFORMANCE, ratios, probe.CONFIRM_PAIRS)
        result = probe.recovery_assessment(initial, confirmation, plans, {}, 1.2)
        self.assertFalse(result["full_suite_qualified"])
        self.assertTrue(result["profiles"]["staged_warp_2"]["target_reached_in_both_passes"])
        confirmation.pop(next(iter(confirmation)))
        with self.assertRaisesRegex(ValueError, "every case and pair"):
            probe.recovery_assessment(initial, confirmation, plans, {}, 1.2)

    def test_recovery_reports_reference_against_same_host_vector_control(self):
        plans = probe.recovery_plans()
        ratios = {"identity": 1., "vector_128": 1.08, "reference_subwarp8": 1.06,
                  "reference_rows16": 1.20, "staged_warp_2": .95,
                  "direct_shared_pipeline": 1.02}
        initial = records(probe.PERFORMANCE, ratios, probe.RECOVERY_PAIRS)
        confirmation = records(probe.PERFORMANCE, ratios, probe.CONFIRM_PAIRS)
        result = probe.recovery_assessment(initial, confirmation, plans, {}, 1.05)
        reference = result["profiles"]["reference_subwarp8"]
        self.assertTrue(reference["target_reached_in_both_passes"])
        self.assertLess(reference["comparison_to_vector"]["confirmation_ratio"], 1.)
        self.assertFalse(reference["comparison_to_vector"]["separated_from_identity_noise"])
        self.assertTrue(result["profiles"]["reference_rows16"]["comparison_to_vector"]["separated_from_identity_noise"])
        noisy_initial = records(probe.PERFORMANCE, {**ratios, "identity": 1.02}, probe.RECOVERY_PAIRS)
        noisy = probe.recovery_assessment(noisy_initial, confirmation, plans, {}, 1.05)
        self.assertFalse(noisy["profiles"]["reference_rows16"]["comparison_to_vector"]["separated_from_identity_noise"])

    def test_all_mapping_modes_contribute_and_partial_selection_is_rejected(self):
        plans = probe.plans()
        data = records(probe.PERFORMANCE, {name: .95 for name in plans}, probe.SCREEN_PAIRS)
        best = probe.NEW_ENTRIES[0]
        for shape in probe.PERFORMANCE:
            ratio = 1.3 if shape[:3] == probe.PERFORMANCE[0][:3] else .9
            data[probe.q.case_key(shape)][best] = records([shape], {best: ratio}, probe.SCREEN_PAIRS)[probe.q.case_key(shape)][best]
        chosen, selected, _, improves = probe.choose_plans(data, plans, {})
        self.assertTrue(improves)
        self.assertEqual(selected["optimized"]["/".join(map(str, probe.PERFORMANCE[0][:3]))], best)
        self.assertEqual(selected["optimized"]["/".join(map(str, probe.PERFORMANCE[-1][:3]))], "baseline")
        for rule in chosen["optimized"]["rules"]:
            self.assertEqual(set(rule["when"]), {"L", "D", "pages"})
        # One fast mapping cannot dictate a geometry's recipe.
        key = probe.q.case_key(probe.PERFORMANCE[0])
        data[key][best] = records(probe.PERFORMANCE[:1], {best: .1}, probe.SCREEN_PAIRS)[key][best]
        self.assertFalse(probe.choose_plans(data, plans, {})[-1])
        del data[key]
        with self.assertRaises(ValueError):
            probe.choose_plans(data, plans, {})

    def test_losing_candidates_do_not_trigger_baseline_confirmation(self):
        plans = probe.plans()
        data = records(probe.PERFORMANCE, {name: .99 for name in plans}, probe.SCREEN_PAIRS)
        self.assertFalse(probe.choose_plans(data, plans, {})[-1])

    def test_launch_change_alone_is_not_a_new_method_gain(self):
        plans = probe.plans()
        ratios = {name: .99 for name in plans}
        ratios["launch_128"] = 1.3
        data = records(probe.PERFORMANCE, ratios, probe.SCREEN_PAIRS)
        self.assertFalse(probe.choose_plans(data, plans, {})[-1])

    def test_page_gather_is_selected_and_generic_checks_exercise_new_code(self):
        plans = probe.plans()
        winner = "staged_page_2"
        ratios = {name: .99 for name in plans}
        ratios[winner] = 1.3
        chosen, selected, _, improves = probe.choose_plans(
            records(probe.PERFORMANCE, ratios, probe.SCREEN_PAIRS), plans, {})
        self.assertTrue(improves)
        self.assertEqual(set(selected["optimized"].values()), {winner})
        for shape in probe.GENERALIZATION:
            execution = probe.q.select(chosen["optimized"], *shape[:3])
            self.assertEqual(execution["entry"], "gather_page_reuse")
            self.assertEqual(execution["blocks"], 128)

    def test_restored_warp_staging_can_win_without_a_new_direct_kernel(self):
        plans = probe.plans()
        ratios = {name: .99 for name in plans}
        ratios["staged_warp_2"] = 1.3
        chosen, selected, _, improves = probe.choose_plans(
            records(probe.PERFORMANCE, ratios, probe.SCREEN_PAIRS), plans, {})
        self.assertTrue(improves)
        self.assertEqual(set(selected["optimized"].values()), {"staged_warp_2"})
        for shape in (*probe.PERFORMANCE, *probe.GENERALIZATION):
            execution = probe.q.select(chosen["optimized"], *shape[:3])
            self.assertEqual(execution["entry"], "gather_warp")
            self.assertEqual(execution["form"], "staged")

    def test_case_regressions_are_reported_without_an_invented_per_case_gate(self):
        ratios = {"identity": 1., "simple": 1.05, "optimized": 1.3}
        data = records(probe.PERFORMANCE, ratios, probe.CONFIRM_PAIRS)
        extra = records(probe.GENERALIZATION, ratios, probe.CONFIRM_PAIRS)
        key = probe.q.case_key(probe.PERFORMANCE[-1])
        data[key]["optimized"] = records(probe.PERFORMANCE[-1:], {"optimized": .9}, probe.CONFIRM_PAIRS)[key]["optimized"]
        result = probe.assessment(data, extra, 1.2)
        self.assertTrue(result["full_suite_qualified"])
        self.assertIn(key, result["optimized"]["regressions"])
        extra.pop(next(iter(extra)))
        with self.assertRaises(ValueError):
            probe.assessment(data, extra, 1.2)

    def test_systematic_identity_bias_cannot_qualify(self):
        ratios = {"identity": 1.04, "simple": 1.05, "optimized": 1.3}
        result = probe.assessment(records(probe.PERFORMANCE, ratios, probe.CONFIRM_PAIRS),
                                  records(probe.GENERALIZATION, ratios, probe.CONFIRM_PAIRS), 1.2)
        self.assertFalse(result["full_suite_qualified"])

    def test_provisional_twenty_percent_is_not_a_hard_headroom_gate(self):
        ratios = {"identity": 1., "simple": 1.02, "optimized": 1.15}
        result = probe.assessment(records(probe.PERFORMANCE, ratios, probe.CONFIRM_PAIRS),
                                  records(probe.GENERALIZATION, ratios, probe.CONFIRM_PAIRS), 1.2)
        self.assertFalse(result["target_established"])
        self.assertTrue(result["full_suite_qualified"])
        self.assertEqual(result["failure_reasons"], [])

    def test_simple_substitution_alone_cannot_establish_further_headroom(self):
        ratios = {"identity": 1., "simple": 1.3, "optimized": 1.3}
        result = probe.assessment(records(probe.PERFORMANCE, ratios, probe.CONFIRM_PAIRS),
                                  records(probe.GENERALIZATION, ratios, probe.CONFIRM_PAIRS), 1.2)
        self.assertTrue(result["target_established"])
        self.assertFalse(result["full_suite_qualified"])


class Orchestration(unittest.TestCase):
    def test_fixed_recovery_repeats_every_profile_without_selecting_a_winner(self):
        self.run_orchestration(improves=True, comparison="recovery")

    def test_fixed_recovery_retains_invalid_profile_without_success_claim(self):
        self.run_orchestration(improves=True, comparison="recovery", invalid_entry="direct_page_stream8")

    def test_all_calls_reset_and_check_all_cases_confirm_independent_inputs(self):
        self.run_orchestration(improves=True)

    def test_no_improvement_stops_before_confirmation(self):
        self.run_orchestration(improves=False)

    def test_invalid_new_kernel_is_rejected_without_discarding_valid_candidates(self):
        self.run_orchestration(improves=True, invalid_entry=probe.NEW_ENTRIES[0])

    def run_orchestration(self, improves, invalid_entry=None, comparison="selection"):
        made, fixtures = [], []
        class CPUStandIn:
            def __init__(self, l, d, *args):
                self.l, self.d = l, d
                self.prepares = self.calls = self.inspections = 0
                made.append(self)
            def prepare(self, fixture): self.prepares += 1
            def timed_call(self, module, plan, pages):
                self.module = module
                self.entry = probe.q.select(plan, self.l, self.d, pages).get("entry")
                self.calls += 1
                if module == 0 or self.entry == "writeback":
                    return .01
                return (.0075 if self.entry in probe.NEW_ENTRIES else .009) if improves else .012
            def inspect(self, fixture):
                self.inspections += 1
                if self.module and (self.entry in probe.q.NEGATIVES or self.entry == invalid_entry):
                    raise probe.q.evaluate.InvalidSubmission("Destination mismatch: CPU test only")
                return {"copies": 2, "chunks": 1}
            def link_reference(self, pages): return {"CPU_test_only": True}
            def diagnostics(self): return {"CPU_test_only": True}
            def close(self): pass
        def fixture(l, d, p, mode, seed, bucket):
            fixtures.append((l, d, p, mode, seed, bucket))
            return SimpleNamespace(src_pages=list(range(p)))
        with tempfile.TemporaryDirectory() as temporary, contextlib.ExitStack() as stack:
            root = Path(temporary)
            q = probe.q
            stack.enter_context(mock.patch.object(q, "RUNTIME", TASK / "environment/workspace/runtime"))
            stack.enter_context(mock.patch.object(q.os, "geteuid", return_value=0))
            for name in ("preflight_memory", "toolchain_info", "hardware_info"):
                stack.enter_context(mock.patch.object(q.evaluate, name, return_value={}))
            stack.enter_context(mock.patch.object(q.host_receipt, "collect", return_value={}))
            stack.enter_context(mock.patch.object(q.evaluate, "require_gen5_x16"))
            stack.enter_context(mock.patch.object(q.evaluate, "Worker", CPUStandIn))
            stack.enter_context(mock.patch.object(q.evaluate, "compile_sources", return_value=root / "dummy.cubin"))
            stack.enter_context(mock.patch.object(q, "make_fixture", side_effect=fixture))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            if comparison == "recovery":
                stack.enter_context(mock.patch.object(probe, "choose_plans", side_effect=AssertionError("Must not select")))
            report = {"controls": [], "edges": [], "completed_pairs": 0}
            probe.run(SimpleNamespace(output=root, budget_seconds=4800, comparison=comparison), report, lambda: None)
            self.assertEqual(len(report["controls"]), 5)
            if comparison == "recovery":
                self.assertEqual(report["status"], "recovery_comparison_complete")
                self.assertFalse(report["full_suite_qualified"])
                self.assertNotIn("selected_plans", report)
                self.assertEqual(len(report["proposal_extra"]), 18)
                self.assertEqual(set(next(iter(report["proposal_extra"].values()))), set(probe.recovery_plans()))
                self.assertEqual(json.loads((root / "fixed-plans.json").read_text()), probe.recovery_plans())
                self.assertEqual(report["plans"]["reference_rows16"],
                                 json.loads((TASK / "solution/reference/row_plan.json").read_text()))
                self.assertFalse((root / "selected-kernels.cu").exists())
                for phase, count in (("recovery_initial", probe.RECOVERY_PAIRS),
                                     ("recovery_confirmation", probe.CONFIRM_PAIRS)):
                    self.assertEqual(len(report[phase]), 24)
                    for row in report[phase].values():
                        self.assertEqual(set(row), set(probe.recovery_plans()))
                        for name in row:
                            if name in report["disqualified"]:
                                self.assertFalse(report["assessment"]["profiles"][name]["valid"])
                                continue
                            self.assertEqual(len(row[name]["pairs"]), count)
                            self.assertEqual([p["seed"] for p in row[name]["pairs"]],
                                             [p["seed"] for p in row["identity"]["pairs"]])
                        for pair in row["identity"]["pairs"]:
                            self.assertEqual([pair["runs"][str(i)]["module"] for i in (0, 1)], [0, 1])
                self.assertFalse({f[4] for f in fixtures if f[5] == 0} &
                                 {f[4] for f in fixtures if f[5] == 1})
                for worker in made:
                    self.assertEqual(worker.prepares, worker.calls)
                    self.assertEqual(worker.calls, worker.inspections)
                return
            self.assertEqual(len(report["screen"]), 24)
            if invalid_entry:
                self.assertIn(invalid_entry, report["disqualified"])
                self.assertTrue(any(not edge["correct"] for edge in report["edges"]))
                self.assertNotIn(invalid_entry, report["selected_profiles"]["optimized"].values())
                for row in report["screen"].values():
                    self.assertEqual(row[invalid_entry]["pairs"], [])
            else:
                self.assertEqual(len(report["edges"]), len(probe.q.kernel_edge_plans(probe.plans())) * 4 + 7 * len(probe.NEW_ENTRIES))
            if improves:
                self.assertEqual(len(report["confirmation"]), 24)
                self.assertEqual(len(report["generalization"]), 3)
                self.assertEqual(len(report["contiguous_copy"]), 8)
                self.assertTrue(report["full_suite_qualified"])  # Simulated, not GPU evidence.
                screen_seeds = {f[4] for f in fixtures if f[5] == 0}
                confirm_seeds = {f[4] for f in fixtures if f[5] == 1}
                self.assertFalse(screen_seeds & confirm_seeds)
                for row in report["confirmation"].values():
                    for pair in row["identity"]["pairs"]:
                        self.assertEqual([pair["runs"][str(i)]["module"] for i in (0, 1)], [0, 1])
                    for name in ("simple", "optimized", "identity"):
                        self.assertEqual(len(row[name]["pairs"]), probe.CONFIRM_PAIRS)
                        self.assertEqual(len(row[name]["warmups"]), probe.CONFIRM_WARMUPS)
                        self.assertEqual(sum(p["order"][0] == 0 for p in row[name]["pairs"]), 3)
            else:
                self.assertEqual(report["status"], "no_improving_candidate")
                self.assertNotIn("confirmation", report)
                self.assertFalse((root / "selected-kernels.cu").exists())
            if improves:
                frozen = root / "first-host.json"
                frozen.write_text(json.dumps({**report, "status": "qualified"}))
                replay = {"controls": [], "edges": [], "completed_pairs": 0}
                probe.run(SimpleNamespace(output=root, budget_seconds=4800, confirm_from=frozen), replay, lambda: None)
                self.assertNotIn("screen", replay)
                self.assertEqual(replay["selected_plans"], report["selected_plans"])
                self.assertEqual(len(replay["confirmation"]), 24)
                frozen.write_text(json.dumps({**report, "status": "qualified", "source_sha256": "wrong"}))
                with self.assertRaisesRegex(ValueError, "source_sha256"):
                    probe.run(SimpleNamespace(output=root, budget_seconds=4800, confirm_from=frozen),
                              {"controls": [], "edges": [], "completed_pairs": 0}, lambda: None)
            for worker in made:
                self.assertEqual(worker.prepares, worker.calls)
                self.assertEqual(worker.calls, worker.inspections)

    def test_budget_failure_retains_evidence_without_success_claim(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with mock.patch.object(probe, "run", side_effect=probe.q.BudgetIncomplete("reserve")), \
                 mock.patch.object(probe.q, "SUBMISSION", root / "submission"), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(probe.main(["--output", str(root / "logs")]), 4)
            report = json.loads((root / "logs/transfer-report.json").read_text())
            self.assertEqual(report["status"], "incomplete_budget")
            self.assertFalse(report["full_suite_qualified"])
            self.assertFalse((root / "submission").exists())


if __name__ == "__main__":
    unittest.main()
