"""Exercise development admission without weakening full validation or HMM checks."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import test_memory_admission as admission_tests

TASK = Path(__file__).resolve().parents[2]
RUNTIMES = (admission_tests.evaluate, admission_tests.protected_evaluate)


class DevelopmentFeedback(unittest.TestCase):
    @staticmethod
    def gen4(index, receipt):
        return {**receipt, "pcie_link_speed": "16.0 GT/s PCIe"}

    def test_only_explicit_development_mode_accepts_consistent_gen4(self):
        for runtime in RUNTIMES:
            helper = admission_tests.MemoryAdmission()
            _, receipts = helper.run_probes(placement=self.gen4, runtime=runtime,
                                             development_only=True)
            self.assertFalse(runtime.require_gen5_x16(receipts, development_only=True))
            with self.assertRaises(runtime.EnvironmentUnsupported):
                runtime.require_gen5_x16(receipts)
            with self.assertRaises(runtime.EnvironmentFailure):
                helper.run_probes((0, b"MEMORY_PROBE stack-read allowed\n"),
                                  placement=self.gen4, runtime=runtime, development_only=True)
            with self.assertRaises(runtime.EnvironmentUnsupported):
                helper.run_probes((78, b""), placement=self.gen4, runtime=runtime,
                                  development_only=True)

    def test_development_still_refuses_missing_changed_or_reduced_width_links(self):
        variants = (
            lambda index, receipt: None,
            lambda index, receipt: {**receipt, "pcie_link_width": "8"},
            lambda index, receipt: {**receipt, "pcie_link_speed": []},
            lambda index, receipt: self.gen4(index, receipt) if index == 8 else receipt,
            lambda index, receipt: {**self.gen4(index, receipt), "pci": "0000:01:00.0"}
                                   if index == 8 else self.gen4(index, receipt),
        )
        for runtime in RUNTIMES:
            for placement in variants:
                with self.subTest(runtime=runtime.__name__, placement=placement):
                    with self.assertRaises(runtime.EnvironmentUnsupported):
                        admission_tests.MemoryAdmission().run_probes(
                            placement=placement, runtime=runtime, development_only=True)

    def test_real_quick_entrypoint_labels_gen4_and_cannot_emit_full_reward(self):
        import fixtures
        for runtime in RUNTIMES:
            _, receipts = admission_tests.MemoryAdmission().run_probes(
                placement=self.gen4, runtime=runtime, development_only=True)
            worker = mock.Mock(device="CPU-ONLY-MOCK", last_inspect_cost={})
            worker.timed_call.return_value = .001
            worker.inspect.return_value = {}
            worker.diagnostics.return_value = {}
            with tempfile.TemporaryDirectory() as directory, contextlib.ExitStack() as stack:
                reports = Path(directory)
                (reports / "reward.json").write_text('{"reward": 1}')
                stack.enter_context(mock.patch.object(runtime, "REPORTS", reports))
                for name, value in (("toolchain_info", {}), ("hardware_info", {}),
                                    ("preflight_memory", receipts), ("compile_sources", reports),
                                    ("Worker", worker)):
                    stack.enter_context(mock.patch.object(runtime, name, return_value=value))
                stack.enter_context(mock.patch.object(runtime.os, "geteuid", return_value=0))
                stack.enter_context(mock.patch.object(runtime.pwd, "getpwuid"))
                stack.enter_context(mock.patch.object(fixtures, "cases",
                    return_value=[(2, 8, 3, "scattered", True)]))
                controls = stack.enter_context(mock.patch.object(runtime, "run_identity_stability",
                    side_effect=AssertionError("Full controls in quick mode")))
                stdout = io.StringIO()
                with contextlib.redirect_stdout(stdout):
                    code = runtime.main(["--quick", "--submission", str(TASK / "environment/workspace/starter")])
                self.assertEqual(code, 0)
                quick = json.loads((reports / "quick.json").read_text())
                self.assertFalse(quick["timing_representative"])
                self.assertIn("Gen4", quick["hardware_warning"])
                self.assertNotIn("reward", quick)
                self.assertFalse((reports / "reward.json").exists())
                self.assertFalse(json.loads(stdout.getvalue().splitlines()[-1])["timing_representative"])
                detail = json.loads((reports / "details.json").read_text())
                self.assertEqual(len(detail["cases"][0]["pairs"]), 4)
                self.assertEqual(worker.prepare.call_count, 12)
                self.assertEqual(worker.inspect.call_count, 12)
                controls.assert_not_called()

    def test_protocol_receipt_changes_when_only_the_allocator_changes(self):
        import timing_stats
        runtime = TASK / "environment/workspace/runtime"
        settings = json.loads((runtime / "settings.json").read_text())
        original = timing_stats.protocol_receipt(runtime, settings)
        with tempfile.TemporaryDirectory() as temporary:
            import shutil
            copied = Path(temporary) / "runtime"
            shutil.copytree(runtime, copied)
            allocator = copied / "mapped_host.h"
            allocator.write_text(allocator.read_text() + "\n// Different allocation implementation receipt.\n")
            changed = timing_stats.protocol_receipt(copied, settings)
        self.assertNotEqual(original["sha256"], changed["sha256"])
        self.assertNotEqual(original["source_sha256"]["mapped_host.h"],
                            changed["source_sha256"]["mapped_host.h"])
        self.assertEqual(original["supervisor_sha256"], changed["supervisor_sha256"])
