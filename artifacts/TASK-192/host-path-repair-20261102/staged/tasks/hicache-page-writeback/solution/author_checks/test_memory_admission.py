"""CPU checks of admission orchestration. These do not emulate CUDA or HMM."""
import json
import importlib.util
import io
from contextlib import ExitStack, redirect_stdout, redirect_stderr
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest import mock

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "environment/workspace/runtime"))
import evaluate
spec = importlib.util.spec_from_file_location("protected_evaluate", TASK / "tests/runtime/evaluate.py")
protected_evaluate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(protected_evaluate)


class MemoryAdmission(unittest.TestCase):
    def run_probes(self, fault=None, placement=None, runtime=evaluate, cold=None,
                   development_only=False):
        seen = []

        def start(command, **kwargs):
            kind = command[-1]
            seen.append(kind)
            receipt = {"pci": "0000:0a:00.0", "pcie_link_speed": "32.0 GT/s PCIe",
                       "pcie_link_width": "16",
                       "pcie_link_observation": "after_trusted_d2h_warmup"}
            if placement is not None:
                receipt = placement(len(seen), receipt)
            if receipt is not None:
                if cold is not None:
                    kwargs["stderr"].write(("PLACEMENT_COLD " + json.dumps(cold) + "\n").encode())
                kwargs["stderr"].write(("PLACEMENT " + json.dumps(receipt) + "\n").encode())
            process = mock.Mock(returncode=0)
            output = f"MEMORY_PROBE {kind} {'allowed' if kind == 'mapped' else 'blocked'}\n".encode()
            process.communicate.return_value = (output, None)
            if fault and len(seen) == 2:
                process.returncode, reply = fault
                process.communicate.return_value = (reply, None)
            return process

        with tempfile.TemporaryDirectory() as directory, \
             mock.patch.object(runtime.subprocess, "Popen", side_effect=start):
            result = runtime.preflight_memory(Path(directory), time.monotonic() + 60,
                                               development_only=development_only)
        return seen, result

    def test_faulting_accesses_have_separate_processes_and_health_checks(self):
        seen, result = self.run_probes()
        self.assertEqual(seen, ["mapped", "stack-read", "stack-write", "heap-read",
                                "heap-write", "mmap-read", "mmap-write", "mapped"])
        self.assertEqual(len(result), 8)
        evaluate.require_gen5_x16(result)
        self.assertEqual({probe["pcie_link"]["pci"] for probe in result}, {"0000:0a:00.0"})

    def test_wrong_or_unverifiable_link_is_infrastructure_unsupported(self):
        variants = {
            "gen4": lambda _, receipt: {**receipt, "pcie_link_speed": "16.0 GT/s PCIe"},
            "x8": lambda _, receipt: {**receipt, "pcie_link_width": "8"},
            "missing": lambda _, receipt: None,
            "different_gpu": lambda index, receipt:
                {**receipt, "pci": "0000:0b:00.0"} if index == 8 else receipt,
            "cold_receipt": lambda _, receipt: {**receipt, "pcie_link_observation": "before_context"},
            "unmarked_receipt": lambda _, receipt: {k:v for k,v in receipt.items()
                                                    if k != "pcie_link_observation"},
            "max32_active16": lambda _, receipt: {**receipt,
                "pcie_link_speed": "16.0 GT/s PCIe", "pcie_max_link_speed": "32.0 GT/s PCIe"},
        }
        for name, placement in variants.items():
            with self.subTest(name=name):
                for runtime in (evaluate, protected_evaluate):
                    with self.assertRaises(runtime.EnvironmentUnsupported):
                        self.run_probes(placement=placement, runtime=runtime)

    def test_idle_gen4_receipt_cannot_override_refreshed_actual_gen5(self):
        cold = {"pci":"0000:8b:00.0","pcie_link_speed":"16.0 GT/s PCIe",
                "pcie_max_link_speed":"32.0 GT/s PCIe","pcie_link_width":"16",
                "pcie_link_observation":"before_context"}
        for runtime in (evaluate,protected_evaluate):
            _,result=self.run_probes(runtime=runtime,cold=cold)
            self.assertEqual(len(result),8)
            self.assertTrue(all(p['pcie_link']['speed']=='32.0 GT/s PCIe' for p in result))

    def test_unsupported_host_stops_before_candidate_compilation(self):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            stack.enter_context(mock.patch.object(protected_evaluate, "REPORTS", Path(directory)))
            stack.enter_context(mock.patch.object(protected_evaluate.os, "geteuid", return_value=0))
            stack.enter_context(mock.patch.object(protected_evaluate.pwd, "getpwuid", return_value=object()))
            stack.enter_context(mock.patch.object(protected_evaluate, "toolchain_info", return_value={}))
            stack.enter_context(mock.patch.object(protected_evaluate, "hardware_info", return_value={}))
            stack.enter_context(mock.patch.object(protected_evaluate, "preflight_memory",
                                          side_effect=protected_evaluate.EnvironmentUnsupported("Gen4 host")))
            compile_sources = stack.enter_context(mock.patch.object(protected_evaluate, "compile_sources"))
            with self.assertRaises(protected_evaluate.EnvironmentUnsupported):
                protected_evaluate.run_evaluation(protected_evaluate.ROOT / "starter", True, {})
            compile_sources.assert_not_called()

    def test_link_refusal_reaches_the_real_report_handler_in_both_images(self):
        for runtime in (evaluate, protected_evaluate):
            with self.subTest(runtime=runtime.__name__), tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
                reports = Path(directory)
                for filename in ("reward.json", "quick.json"):
                    (reports / filename).write_text('{"reward": 1}')

                def start(command, **kwargs):
                    kind = command[-1]
                    receipt = {"pci": "0000:00:09.0", "pcie_link_speed": "16.0 GT/s PCIe",
                               "pcie_link_width": "16",
                               "pcie_link_observation": "after_trusted_d2h_warmup"}
                    kwargs["stderr"].write(("PLACEMENT " + json.dumps(receipt) + "\n").encode())
                    process = mock.Mock(returncode=0)
                    expected = "allowed" if kind == "mapped" else "blocked"
                    process.communicate.return_value = (f"MEMORY_PROBE {kind} {expected}\n".encode(), None)
                    return process

                stack.enter_context(mock.patch.object(runtime, "REPORTS", reports))
                stack.enter_context(mock.patch.object(runtime.os, "geteuid", return_value=0))
                stack.enter_context(mock.patch.object(runtime.pwd, "getpwuid", return_value=object()))
                stack.enter_context(mock.patch.object(runtime, "toolchain_info", return_value={}))
                stack.enter_context(mock.patch.object(runtime, "hardware_info", return_value={}))
                stack.enter_context(mock.patch.object(runtime.subprocess, "Popen", side_effect=start))
                compile_sources = stack.enter_context(mock.patch.object(runtime, "compile_sources"))
                output, errors = io.StringIO(), io.StringIO()
                with redirect_stdout(output), redirect_stderr(errors):
                    code = runtime.main(["--submission", str(TASK / "environment/workspace/starter")])
                self.assertEqual(code, 1)
                compile_sources.assert_not_called()
                marker = json.loads((reports / "environment_unsupported.json").read_text())
                self.assertIn("Gen5 x16 required", marker["reason"])
                self.assertIn("16.0 GT/s PCIe", marker["reason"])
                self.assertEqual(json.loads((reports / "details.json").read_text())["status"],
                                 "environment_unsupported")
                self.assertFalse((reports / "reward.json").exists())
                self.assertFalse((reports / "quick.json").exists())
                self.assertTrue(list(reports.glob("memory-*.log")))

    def test_normal_exit_is_not_enough_without_expected_probe_evidence(self):
        with self.assertRaises(evaluate.EnvironmentFailure) as error:
            self.run_probes((0, b"MEMORY_PROBE stack-read allowed\n"))
        self.assertNotIsInstance(error.exception, evaluate.EnvironmentUnsupported)

    def test_admission_refusal_is_the_only_retry_classification(self):
        with self.assertRaises(evaluate.EnvironmentUnsupported):
            self.run_probes((78, b""))
        for code in (1, 2, 3, -31):
            with self.subTest(code=code), self.assertRaises(evaluate.EnvironmentFailure) as error:
                self.run_probes((code, b""))
            self.assertNotIsInstance(error.exception, evaluate.EnvironmentUnsupported)

    def test_worker_failure_after_admission_cannot_request_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            worker = evaluate.Worker.__new__(evaluate.Worker)
            worker.stderr_path = Path(directory) / "worker.log"
            worker.stderr_path.write_text('ENV_UNSUPPORTED: late fault')
            worker.process = mock.Mock()
            worker.process.poll.return_value = 78
            worker.candidate_phase = False
            with self.assertRaises(evaluate.EnvironmentFailure) as error:
                worker.failure("worker died")
            self.assertNotIsInstance(error.exception, evaluate.EnvironmentUnsupported)


if __name__ == "__main__":
    unittest.main()
