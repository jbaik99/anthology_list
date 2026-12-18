"""Regression checks for the proposed ordering and preparation correction."""
import importlib.util
from pathlib import Path
import sys
import unittest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "environment/workspace/runtime"))
import evaluate
from timing_order import balanced_orders
from timing_stats import summarize_pairs, protocol_receipt


class BalancedPreparation(unittest.TestCase):
    def test_pair_stages_once_then_both_calls_do_identical_worker_resets(self):
        operations = []
        class Fixture:
            @property
            def expected(self):
                operations.append("private-oracle")
            src_pages = b"source"
            dst_pages = b"destination"
        class Transport:
            def load(self, fixture):
                operations.append("transport")
        worker = object.__new__(evaluate.Worker)
        worker.loaded_fixture = None
        worker.transport = Transport()
        worker.send = lambda value: operations.append("worker-request")
        worker.line = lambda: b"PREPARED\n"
        fixture = Fixture()
        worker.stage(fixture)
        self.assertEqual(operations, ["private-oracle", "transport"])
        operations.clear()
        worker.prepare(fixture)
        first = list(operations)
        operations.clear()
        worker.prepare(fixture)
        self.assertEqual(first, operations)
        self.assertEqual(operations, ["worker-request"] * 3)

    def test_new_pair_refreshes_transport_even_when_fixture_object_is_reused(self):
        from unittest import mock
        fixture = mock.Mock()
        worker = object.__new__(evaluate.Worker)
        worker.transport = mock.Mock()
        worker.loaded_fixture = None
        worker.stage(fixture)
        worker.stage(fixture)
        self.assertEqual(worker.transport.load.call_count, 2)

    def test_failed_input_stage_cannot_leave_previous_fixture_marked_loaded(self):
        from unittest import mock
        fixture = mock.Mock()
        worker = object.__new__(evaluate.Worker)
        worker.transport = mock.Mock()
        worker.loaded_fixture = fixture
        worker.transport.load.side_effect = ValueError("input staging failure")
        with self.assertRaises(ValueError):
            worker.stage(fixture)
        self.assertIsNone(worker.loaded_fixture)

    def test_staging_once_still_resets_answer_destination_before_second_call(self):
        import numpy as np
        from fixtures import make_fixture
        fixture = make_fixture(2, 8, 1, "boundary", 192, 0)
        class Transport:
            def load(self, current):
                self.initial = tuple(array.copy() for array in current.initial)
        worker = object.__new__(evaluate.Worker)
        worker.transport = Transport()
        worker.loaded_fixture = None
        def send(value):
            if isinstance(value, bytes) and value.startswith(b"PREPARE"):
                worker.destination = tuple(array.copy() for array in worker.transport.initial)
        worker.send = send
        worker.line = lambda: b"PREPARED\n"
        worker.stage(fixture)
        worker.prepare(fixture)
        for actual, expected in zip(worker.destination, fixture.expected):
            actual[:] = expected
        worker.prepare(fixture)
        for kv in range(2):
            for page in fixture.dst_pages:
                page = int(page)
                actual = worker.destination[kv][page * 64:(page + 1) * 64]
                expected = fixture.expected[kv][page * 64:(page + 1) * 64]
                self.assertTrue(np.all(actual != expected))


class PredeclaredOrder(unittest.TestCase):
    def test_quick_executes_checked_warmups_and_four_pairs_without_full_controls(self):
        import contextlib
        import io
        import tempfile
        from unittest import mock
        import fixtures
        worker = mock.Mock(device="CPU-ONLY-MOCK", last_inspect_cost={})
        worker.timed_call.return_value = .001
        worker.inspect.return_value = {}
        worker.diagnostics.return_value = {}
        report = {}
        with tempfile.TemporaryDirectory() as directory, contextlib.ExitStack() as stack:
            for name, value in (("REPORTS", Path(directory)), ("toolchain_info", {}),
                                ("hardware_info", {}), ("preflight_memory", []),
                                ("require_gen5_x16", None), ("compile_sources", Path(directory))):
                if name == "REPORTS": stack.enter_context(mock.patch.object(evaluate, name, value))
                else: stack.enter_context(mock.patch.object(evaluate, name, return_value=value))
            stack.enter_context(mock.patch.object(evaluate.pwd, "getpwuid"))
            stack.enter_context(mock.patch.object(evaluate.os, "geteuid", return_value=0))
            stack.enter_context(mock.patch.object(evaluate, "Worker", return_value=worker))
            controls = stack.enter_context(mock.patch.object(evaluate, "run_identity_stability",
                                                           side_effect=AssertionError("full controls in quick")))
            stack.enter_context(mock.patch.object(fixtures, "cases", return_value=[(2,8,3,"scattered",True)]))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            result = evaluate.run_evaluation(TASK/"environment/workspace/starter", True, report)
        self.assertEqual(result["invalid"], 0)
        self.assertEqual(len(report["cases"][0]["pairs"]), 4)
        self.assertEqual(len(report["cases"][0]["warmup_pairs"]), 2)
        self.assertEqual(worker.prepare.call_count, 12)
        self.assertEqual(worker.inspect.call_count, 12)
        self.assertFalse(report["stability_summary"]["performed"])
        controls.assert_not_called()

    def test_medium_identity_uses_the_same_fixed_192_pairs_and_full_checks(self):
        import json
        import tempfile
        from unittest import mock
        import fixtures
        worker = mock.Mock(device="CPU-ONLY-MOCK")
        worker.timed_call.return_value = .001
        worker.inspect.return_value = {}
        worker.diagnostics.return_value = {}
        settings = json.loads((TASK/"environment/workspace/runtime/settings.json").read_text())
        report = {"stability_mapping_bucket": "CPU-ONLY"}
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(evaluate, "REPORTS", Path(directory)), \
                 mock.patch.object(evaluate, "Worker", return_value=worker) as factory, \
                 mock.patch.object(fixtures, "make_fixture", return_value=object()):
                evaluate.run_identity_stability(32, 256, 8, "TRUSTED", {}, Path(directory),
                                                settings, 123., report, "before")
        self.assertEqual(factory.call_args.args[2:4], ("TRUSTED", "TRUSTED"))
        self.assertEqual(len(report["stability_controls"][0]["pairs"]), 192)
        self.assertEqual(worker.prepare.call_count, 388)
        self.assertEqual(worker.stage.call_count, 194)
        self.assertEqual(worker.inspect.call_count, 388)
        self.assertEqual(settings["medium_pairs"], settings["small_pairs"])
        self.assertEqual(settings["pairs"], 12)

    def test_balanced_in_each_block_and_for_complete_run(self):
        for count in (0, 2, 6, 12, 48, 192):
            for seed in range(100):
                orders = balanced_orders(count, [seed, "fixed geometry"])
                self.assertEqual(len(orders), count)
                self.assertEqual(sum(o[0] == 0 for o in orders), count // 2)
                for start in range(0, count, 4):
                    block = orders[start:start+4]
                    self.assertEqual(sum(o[0] == 0 for o in block), len(block) // 2)
                self.assertTrue(all(set(o) == {0, 1} for o in orders))

    def test_reproducible_without_a_timing_or_submission_argument(self):
        self.assertEqual(balanced_orders(192, [1, 2, "timed"]),
                         balanced_orders(192, [1, 2, "timed"]))
        self.assertGreater(len({tuple(balanced_orders(48, [seed])) for seed in range(20)}), 10)

    def test_single_correctness_pair_requires_explicit_permission(self):
        for value in (-2, 1, 3, True, 1.0):
            with self.assertRaises(ValueError):
                balanced_orders(value, "key")
        self.assertEqual(len(balanced_orders(1, "edge", allow_single=True)), 1)

    def test_fixed_latency_ratio_and_every_observation_are_preserved(self):
        for seed in range(100):
            orders = balanced_orders(48, [seed])
            pairs = [{"order": list(order), "runs": {
                "0": {"seconds": .0015}, "1": {"seconds": .001}}} for order in orders]
            self.assertAlmostEqual(summarize_pairs(pairs)["speedup"], 1.5)
            self.assertEqual(len(pairs), 48)

    def test_both_runtime_receipts_bind_the_new_schedule(self):
        import json
        paths = [TASK / "environment/workspace/runtime", TASK / "tests/runtime"]
        receipts = [protocol_receipt(p, json.loads((p/"settings.json").read_text())) for p in paths]
        self.assertEqual(receipts[0], receipts[1])
        self.assertIn("timing_order.py", receipts[0]["source_sha256"])
        self.assertEqual(receipts[0]["version"], "trusted-order-paired-median-pinned-v13")
        self.assertIn("native_io.cpp",receipts[0]["source_sha256"])
        self.assertIn("native_io.py",receipts[0]["source_sha256"])
        self.assertIn("active_link.h",receipts[0]["source_sha256"])
        self.assertIn("placement.h",receipts[0]["source_sha256"])


if __name__ == "__main__":
    unittest.main()
