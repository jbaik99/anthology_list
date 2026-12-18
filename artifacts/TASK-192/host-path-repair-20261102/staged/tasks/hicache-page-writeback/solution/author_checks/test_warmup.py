"""Check timing acceptance through the real evaluator's case loop, without CUDA."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "environment/workspace/runtime"))
import evaluate
import fixtures
from plan import InvalidSubmission


class WarmupChecks(unittest.TestCase):
    def evaluate_one_case(self, fail_warmup=False, regression=False, fail_regression=False,
                          order_bias=False, primary_large=False):
        worker = mock.Mock(device="test-only")
        worker.last_inspect_cost = {"snapshot_seconds": 0.25, "oracle_seconds": 0.125}
        # Deliberately large warm-up ratios must never appear in accepted pairs.
        worker.timed_call.side_effect = lambda module, plan, pages: (
            (1 if module == 0 else 100) if pages == 64 else
            (1.5 if worker.timed_call.call_count % 2 else 1) if order_bias else
            ((100 if worker.timed_call.call_count <= 4 else 2) if module == 0 else 1))
        worker.inspect.return_value = {"copies": 0, "chunks": 1}
        worker.diagnostics.return_value = {"ipc_roundtrip_seconds": [0.00001]}
        if fail_warmup:
            worker.inspect.side_effect = [{}, InvalidSubmission("bad candidate warm-up")]
        if fail_regression:
            worker.inspect.side_effect = [{}] * 389 + [InvalidSubmission("bad large transfer")]
        fixture = object()
        report = {}
        with tempfile.TemporaryDirectory() as temporary, contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(evaluate, "REPORTS", Path(temporary)))
            stack.enter_context(mock.patch.object(evaluate.os, "geteuid", return_value=0))
            stack.enter_context(mock.patch.object(evaluate.pwd, "getpwuid", return_value=object()))
            stack.enter_context(mock.patch.object(evaluate, "preflight_memory", return_value=[]))
            stack.enter_context(mock.patch.object(evaluate, "require_gen5_x16", return_value=True))
            stack.enter_context(mock.patch.object(evaluate, "toolchain_info", return_value={"nvcc": "test-only"}))
            stack.enter_context(mock.patch.object(evaluate, "hardware_info", return_value={}))
            stack.enter_context(mock.patch.object(evaluate, "compile_sources", return_value=Path(temporary) / "mock.cubin"))
            # These tests isolate candidate warm-up acceptance. The independent
            # baseline-only worker and refusal path have separate integration tests.
            def stable(*args):
                args[-2].setdefault("stability_controls", []).append(
                    {"summary": {"passed": True, "speedup": 1.}})
            stack.enter_context(mock.patch.object(evaluate, "run_identity_stability", side_effect=stable))
            stack.enter_context(mock.patch.object(evaluate, "Worker", return_value=worker))
            stack.enter_context(mock.patch.object(fixtures, "cases", return_value=(
                [(16, 256, 4, "scattered", True)] +
                ([(64, 1024, 64, "scattered", True)] if primary_large else []))))
            stack.enter_context(mock.patch.object(fixtures, "regression_cases", return_value=(
                [(64, 1024, 64, "scattered", True)] if regression else [])))
            stack.enter_context(mock.patch.object(fixtures, "make_fixture", return_value=fixture))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            result = evaluate.run_evaluation(evaluate.ROOT / "starter", False, report)
        return result, report, worker

    def test_warmups_are_checked_but_excluded_from_accepted_pairs(self):
        result, report, worker = self.evaluate_one_case()
        case = report["cases"][0]
        self.assertEqual(len(case["warmup_pairs"]), 2)
        self.assertEqual(len(case["pairs"]), 192)
        self.assertEqual([p["speedup"] for p in case["warmup_pairs"]], [100, 100])
        self.assertEqual([p["speedup"] for p in case["pairs"]], [2] * 192)
        self.assertEqual(case["pairs"][0]["runs"]["1"]["snapshot_seconds"], 0.25)
        self.assertEqual(case["pairs"][0]["runs"]["1"]["oracle_seconds"], 0.125)
        # All 388 outputs receive complete checks, including the four warmups.
        self.assertEqual(result["speedup"], 2)
        self.assertNotIn("target_speedup", report["settings"])
        self.assertEqual(worker.prepare.call_count, 388)
        self.assertEqual(worker.inspect.call_count, 388)
        worker.close.assert_called_once()

    def test_incorrect_warmup_is_rejected_before_any_score(self):
        with self.assertRaises(InvalidSubmission):
            self.evaluate_one_case(fail_warmup=True)

    def test_first_call_penalty_cancels_across_orders(self):
        result, report, _ = self.evaluate_one_case(order_bias=True)
        self.assertEqual(report["cases"][0]["order_medians"], {"0": 1.5, "1": 1 / 1.5})
        self.assertAlmostEqual(result["speedup"], 1.)
        self.assertNotIn("reward", result)

    def test_large_regression_is_timed_checked_and_reported_outside_primary_metric(self):
        result, report, worker = self.evaluate_one_case(regression=True)
        self.assertEqual(result["speedup"], 2)
        self.assertAlmostEqual(report["large_transfer_regression"]["speedup"], .01)
        self.assertTrue(report["large_transfer_regression"]["advisory_only"])
        self.assertTrue(report["large_transfer_regression"]["correctness_required"])
        self.assertFalse(report["large_transfer_regression"]["in_primary_aggregate"])
        self.assertNotIn("reward", result)
        self.assertEqual(worker.inspect.call_count, 404)
        self.assertEqual(len(report["cases"][1]["pairs"]), 6)
        self.assertFalse(report["cases"][1]["scored"])
        self.assertEqual(report["cases"][0]["order_medians"], {"0": 2, "1": 2})

    def test_wrong_large_transfer_still_rejects_the_submission(self):
        with self.assertRaisesRegex(InvalidSubmission, "bad large transfer"):
            self.evaluate_one_case(regression=True, fail_regression=True)

    def test_large_proposal_case_contributes_to_the_primary_aggregate(self):
        result, report, worker = self.evaluate_one_case(primary_large=True)
        self.assertAlmostEqual(result["speedup"], (2 * .01) ** .5)
        self.assertTrue(all(c["scored"] for c in report["cases"]))
        self.assertEqual(len(report["cases"][1]["pairs"]), 12)
        self.assertNotIn("large_transfer_regression", report)
        self.assertEqual(worker.prepare.call_count, 416)
        self.assertEqual(worker.inspect.call_count, 416)


if __name__ == "__main__":
    unittest.main()
