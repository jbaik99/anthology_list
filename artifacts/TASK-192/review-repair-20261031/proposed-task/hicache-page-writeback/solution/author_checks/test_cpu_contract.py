"""CPU checks for independent invariants; no compilation or GPU execution."""
import contextlib
import copy
import fcntl
import importlib.util
import io
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

TASK = Path(__file__).resolve().parents[2]
RUNTIME = TASK / "environment/workspace/runtime"
sys.path.insert(0, str(RUNTIME))
from plan import InvalidSubmission, select, validate_plan
import evaluate


class Plans(unittest.TestCase):
    def test_only_original_execution_forms_and_options_are_accepted(self):
        staged = {"version": 1, "default": {"form": "staged", "entry": "gather", "blocks": 128,
            "threads": 128, "slots": 2, "chunk_pages": 8}, "rules": []}
        validate_plan(staged)
        select(staged, 64, 1024, 64)
        for key, value in (("copy_mode", "individual"), ("copy_mode", "batch"),
                           ("page_order", "request"), ("page_order", "destination")):
            invalid = copy.deepcopy(staged)
            invalid["default"][key] = value
            with self.assertRaises(InvalidSubmission):
                validate_plan(invalid)
        staged["default"] = {"form": "copy_2d"}
        with self.assertRaises(InvalidSubmission):
            validate_plan(staged)

    def setUp(self):
        self.plan = {"version": 1, "default": {"form": "direct", "entry": "writeback", "blocks": 2, "threads": 1024}, "rules": []}

    def test_no_data_or_split_dependent_rules(self):
        self.plan["rules"] = [{"when": {"seed": 42}, "execute": self.plan["default"]}]
        with self.assertRaises(InvalidSubmission):
            validate_plan(self.plan)

    def test_actual_geometry_enforces_shared_scratch_limit(self):
        self.plan["default"] = {"form": "staged", "entry": "gather", "blocks": 256,
                                "threads": 256, "chunk_pages": 8, "slots": 2}
        validate_plan(self.plan)
        select(self.plan, 64, 1024, 64)
        self.plan["default"]["chunk_pages"] = 9
        with self.assertRaises(InvalidSubmission):
            select(self.plan, 64, 1024, 64)

    def test_reject_boolean_dimensions_and_unknown_keys(self):
        for field, value in (("blocks", True), ("threads", 33), ("host_command", "anything")):
            plan = copy.deepcopy(self.plan)
            plan["default"][field] = value
            with self.assertRaises(InvalidSubmission):
                validate_plan(plan)

    def test_mirrored_evaluator_has_no_drift(self):
        for path in RUNTIME.rglob("*"):
            if path.is_file() and path.name not in {"suite.json", "CONTRACT.md"} and "__pycache__" not in path.parts:
                relative = path.relative_to(RUNTIME)
                visible = path.read_bytes()
                protected = (TASK / "tests/runtime" / relative).read_bytes()
                if relative == Path("evaluate.py"):
                    # The only intended evaluator difference is the development
                    # warning for a non-Gen5 host; protected timing rejects it.
                    preflight = b"    require_gen5_x16(results)\n    return results"
                    self.assertEqual(protected.count(preflight), 1)
                    visible = visible.replace(b"    return results\n\n\ndef child_limits",
                                              preflight + b"\n\n\ndef child_limits", 1)
                    warning = (b"        try:\n"
                               b"            require_gen5_x16(report[\"memory_admission\"])\n"
                               b"        except EnvironmentUnsupported as exc:\n"
                               b"            # Keep local validation usable on a different host class.\n"
                               b"            report[\"pcie_link_warning\"] = str(exc)\n"
                               b"            report[\"timing_representative\"] = False\n"
                               b"            print(f\"Warning: {exc}; timing may differ on a Gen5 x16 link\", flush=True)\n")
                    self.assertEqual(visible.count(warning), 1)
                    visible = visible.replace(warning, b"", 1)
                self.assertEqual(visible, protected, str(relative))
        self.assertEqual((TASK / "environment/workspace/writeback_abi.cuh").read_bytes(), (TASK / "tests/writeback_abi.cuh").read_bytes())
        for filename in ("kernels.cu", "plan.json", "summary.md"):
            self.assertEqual((TASK / "environment/workspace/starter" / filename).read_bytes(), (TASK / "tests/starter" / filename).read_bytes())


class ReportContract(unittest.TestCase):
    """Exercise the real report entrypoint with GPU evaluation substituted."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="hicache-cpu-reports-")
        self.addCleanup(temporary.cleanup)
        self.reports = Path(temporary.name)
        patcher = mock.patch.object(evaluate, "REPORTS", self.reports)
        patcher.start()
        self.addCleanup(patcher.stop)
        writer = mock.patch.object(evaluate, "RESULT_WRITER", TASK / "environment/trusted/result_writer.py")
        writer.start()
        self.addCleanup(writer.stop)
        self.result = {"reward": 1.0, "invalid": 0, "speedup": 1.1,
                       "latency_ms": 2.0, "payload_gbps": 3.0}
        for filename in ("reward.json", "reward.txt", "quick.json", "details.json", "environment_unsupported.json"):
            (self.reports / filename).write_text("stale output")

    def invoke(self, args=(), error=None):
        with mock.patch.object(evaluate, "run_evaluation", return_value=self.result,
                               side_effect=error) as computation:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = evaluate.main(list(args))
        return code, computation

    def test_full_result_has_finite_numeric_metrics(self):
        code, computation = self.invoke()
        self.assertEqual(code, 0)
        computation.assert_called_once()
        output = json.loads((self.reports / "reward.json").read_text())
        self.assertEqual(output, self.result)
        for key in ("reward", "invalid", "speedup", "latency_ms", "payload_gbps"):
            self.assertIn(type(output[key]), (int, float))
            self.assertTrue(math.isfinite(output[key]))
        self.assertEqual((self.reports / "reward.json").stat().st_mode & 0o777, 0o600)
        self.assertFalse((self.reports / "quick.json").exists())
        self.assertFalse((self.reports / "reward.txt").exists())
        self.assertFalse((self.reports / "environment_unsupported.json").exists())

    def test_invalid_submission_replaces_previous_success(self):
        code, _ = self.invoke(error=InvalidSubmission("bad submission"))
        self.assertEqual(code, 0)
        output = json.loads((self.reports / "reward.json").read_text())
        self.assertEqual(output["invalid"], 1)
        self.assertEqual(output["reward"], 0)
        self.assertEqual(json.loads((self.reports / "details.json").read_text())["status"], "invalid")
        self.assertFalse((self.reports / "environment_unsupported.json").exists())

    def test_environment_failure_cannot_reuse_previous_success(self):
        code, _ = self.invoke(error=evaluate.EnvironmentFailure("host unavailable"))
        self.assertNotEqual(code, 0)
        for filename in ("reward.json", "reward.txt", "quick.json"):
            self.assertFalse((self.reports / filename).exists(), filename)
        self.assertEqual(json.loads((self.reports / "details.json").read_text())["status"], "environment_error")
        self.assertFalse((self.reports / "environment_unsupported.json").exists())

    def test_only_admission_refusal_requests_environment_retry(self):
        code, _ = self.invoke(error=evaluate.EnvironmentUnsupported("unknown driver"))
        self.assertEqual(code, 1)
        self.assertEqual(json.loads((self.reports / "environment_unsupported.json").read_text()),
                         {"reason": "unknown driver"})
        self.assertFalse((self.reports / "reward.json").exists())
        self.assertFalse((self.reports / "quick.json").exists())

    def test_result_writer_failure_cannot_leave_a_valid_full_result(self):
        with mock.patch.object(evaluate.subprocess, "check_output", side_effect=OSError("unavailable")):
            code, _ = self.invoke()
        self.assertEqual(code, 1)
        self.assertFalse((self.reports / "reward.json").exists())
        self.assertEqual(json.loads((self.reports / "details.json").read_text())["status"], "environment_error")

    def test_quick_result_cannot_masquerade_as_full_validation(self):
        code, computation = self.invoke(("--quick",))
        self.assertEqual(code, 0)
        self.assertTrue(computation.call_args.args[1])
        feedback = {key: value for key, value in self.result.items() if key != "reward"}
        self.assertEqual(json.loads((self.reports / "quick.json").read_text()), feedback)
        self.assertNotIn("reward", json.loads((self.reports / "details.json").read_text())["result"])
        self.assertFalse((self.reports / "reward.json").exists())

    def test_concurrent_run_does_not_touch_active_reports(self):
        with (self.reports / ".lock").open("w") as owner:
            fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
            code, computation = self.invoke()
            self.assertNotEqual(code, 0)
            computation.assert_not_called()
            for filename in ("reward.json", "reward.txt", "quick.json", "details.json"):
                self.assertEqual((self.reports / filename).read_text(), "stale output")


@unittest.skipUnless(importlib.util.find_spec("numpy"), "NumPy required for oracle checks")
class Oracle(unittest.TestCase):
    def test_selected_poison_differs_word_for_word_and_oracle_is_indexed_copy(self):
        import numpy as np
        from fixtures import make_fixture
        for parity in (0, 1):
            fixture = make_fixture(2, 8, 3, "boundary", 123, parity)
            for kv in range(2):
                for src, dst in zip(fixture.src_pages, fixture.dst_pages):
                    src, dst = int(src), int(dst)
                    answer = fixture.expected_page(kv, dst)
                    self.assertTrue(np.all(fixture.initial[kv][dst * 64:(dst + 1) * 64] != answer))
                    for token in (0, 63):
                        for layer in range(2):
                            np.testing.assert_array_equal(answer[token, layer], fixture.sources[kv][layer, src * 64 + token])

    def test_split_domains_disjoint_for_all_mapping_classes(self):
        import numpy as np
        from fixtures import page_mapping, mapping_bucket
        for count in (1, 4, 8, 16, 32, 64):
            for kind in ("contiguous", "permuted", "scattered"):
                for parity in (0, 1):
                    src, dst = page_mapping(np.random.default_rng(11), count, kind, parity)
                    self.assertEqual(mapping_bucket(src, dst), parity)
                    self.assertEqual(len(set(map(int, dst))), count)

    def test_stale_destination_accepts_skip_copy_but_fresh_destination_does_not(self):
        import numpy as np
        from fixtures import make_fixture
        fixture = make_fixture(2, 8, 1, "boundary", 456, 0)
        page = int(fixture.dst_pages[0])
        expected = fixture.expected_page(0, page)
        stale = expected.copy()  # what a previous baseline leaves behind
        self.assertTrue(np.array_equal(stale, expected))  # a no-op would pass
        fresh = fixture.initial[0][page * 64:(page + 1) * 64].copy()
        fresh[0, :, 0] = expected[0, :, 0]  # the one-word-per-layer control
        self.assertFalse(np.array_equal(fresh, expected))


if __name__ == "__main__":
    unittest.main()
