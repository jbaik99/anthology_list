from pathlib import Path
import difflib

OUT = Path(__file__).resolve().parent
TASK = OUT / "staged/tasks/hicache-page-writeback"
TASK.parent.mkdir(parents=True, exist_ok=True)
if not TASK.exists():
    (OUT / "staged-task").rename(TASK)


def replace(path, old, new):
    file = TASK / path
    text = file.read_text()
    assert text.count(old) == 1, (path, old[:100])
    file.write_text(text.replace(old, new, 1))


SETUP = '''"""Check installed runtime files before starting a session.

Hardware admission belongs to validation, where compatibility failures have
their normal diagnostic and host-replacement handling.
"""
import json
import os
from pathlib import Path
import sys


def check_installation(worker=Path("/opt/hicache/worker"),
                       interface=Path("/workspace/writeback_abi.cuh")):
    if not worker.is_file() or not os.access(worker, os.X_OK):
        raise RuntimeError("Missing executable GPU worker")
    if not interface.is_file():
        raise RuntimeError("Missing write-back interface")
    return {"worker": str(worker), "interface": str(interface)}


def main():
    try:
        receipt = check_installation()
    except (OSError, RuntimeError) as error:
        print(json.dumps({"status": "setup_error", "reason": str(error)}), file=sys.stderr)
        return 1
    print(json.dumps({"status": "ready", **receipt}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''
for path in ("environment/workspace/runtime/setup_check.py", "tests/runtime/setup_check.py"):
    (TASK / path).write_text(SETUP)

visible = TASK / "environment/workspace/runtime/evaluate.py"
protected = TASK / "tests/runtime/evaluate.py"
text = visible.read_text()
old = "    return results\n\n\ndef child_limits"
assert text.count(old) == 1
text = text.replace(old, "    require_gen5_x16(results)\n    return results\n\n\ndef child_limits", 1)
warning = '''        try:
            require_gen5_x16(report["memory_admission"])
        except EnvironmentUnsupported as exc:
            # Keep local validation usable on a different host class.
            report["pcie_link_warning"] = str(exc)
            report["timing_representative"] = False
            print(f"Warning: {exc}; timing may differ on a Gen5 x16 link", flush=True)
'''
assert text.count(warning) == 1
text = text.replace(warning, "", 1)
assert text == protected.read_text()
visible.write_text(text)

path = TASK / "solution/author_checks/test_cpu_contract.py"
text = path.read_text()
start = text.index('                if relative == Path("evaluate.py"):\n')
end = text.index('                self.assertEqual(visible, protected, str(relative))', start)
path.write_text(text[:start] + text[end:])

(TASK / "solution/author_checks/test_setup_check.py").write_text('''"""CPU checks of installation health, without GPU discovery or link gating."""
import contextlib
import ctypes
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

TASK = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "hicache_setup_check", TASK / "environment/workspace/runtime/setup_check.py")
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class SetupCheck(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.worker = self.root / "worker"
        self.worker.write_text("installed runtime")
        self.worker.chmod(0o755)
        self.interface = self.root / "writeback_abi.cuh"
        self.interface.write_text("installed interface")

    def test_installed_files_pass_without_cuda_or_pcie_discovery(self):
        with mock.patch.object(ctypes, "CDLL", side_effect=AssertionError("CUDA in healthcheck")), \\
             mock.patch.object(Path, "read_text", side_effect=AssertionError("PCIe in healthcheck")):
            receipt = setup.check_installation(self.worker, self.interface)
        self.assertEqual(receipt, {"worker": str(self.worker), "interface": str(self.interface)})

    def test_missing_worker_is_a_real_installation_error(self):
        with self.assertRaisesRegex(RuntimeError, "executable GPU worker"):
            setup.check_installation(self.root / "missing", self.interface)

    def test_nonexecutable_worker_is_a_real_installation_error(self):
        self.worker.chmod(0o644)
        with self.assertRaisesRegex(RuntimeError, "executable GPU worker"):
            setup.check_installation(self.worker, self.interface)

    def test_missing_interface_is_a_real_installation_error(self):
        with self.assertRaisesRegex(RuntimeError, "write-back interface"):
            setup.check_installation(self.worker, self.root / "missing.cuh")

    def test_main_reports_setup_errors_without_calling_them_host_rejections(self):
        error = io.StringIO()
        with mock.patch.object(setup, "check_installation", side_effect=RuntimeError("missing worker")), \\
             contextlib.redirect_stderr(error):
            self.assertEqual(setup.main(), 1)
        self.assertEqual(json.loads(error.getvalue()),
                         {"status": "setup_error", "reason": "missing worker"})


if __name__ == "__main__":
    unittest.main()
''')

path = TASK / "solution/author_checks/test_memory_admission.py"
text = path.read_text()
old = '''                _, visible = self.run_probes(placement=placement)
                with self.assertRaises(evaluate.EnvironmentUnsupported):
                    evaluate.require_gen5_x16(visible)
                with self.assertRaises(protected_evaluate.EnvironmentUnsupported):
                    self.run_probes(placement=placement, runtime=protected_evaluate)
'''
new = '''                for runtime in (evaluate, protected_evaluate):
                    with self.assertRaises(runtime.EnvironmentUnsupported):
                        self.run_probes(placement=placement, runtime=runtime)
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)
start = text.index('    def test_agent_link_mismatch_warns_and_continues_to_build(self):\n')
end = text.index('    def test_normal_exit_is_not_enough_without_expected_probe_evidence(self):\n', start)
test = '''    def test_link_refusal_reaches_the_real_report_handler_in_both_images(self):
        for runtime in (evaluate, protected_evaluate):
            with self.subTest(runtime=runtime.__name__), tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
                reports = Path(directory)
                for filename in ("reward.json", "quick.json"):
                    (reports / filename).write_text('{"reward": 1}')

                def start(command, **kwargs):
                    kind = command[-1]
                    receipt = {"pci": "0000:00:09.0", "pcie_link_speed": "16.0 GT/s PCIe",
                               "pcie_link_width": "16"}
                    kwargs["stderr"].write(("PLACEMENT " + json.dumps(receipt) + "\\n").encode())
                    process = mock.Mock(returncode=0)
                    expected = "allowed" if kind == "mapped" else "blocked"
                    process.communicate.return_value = (f"MEMORY_PROBE {kind} {expected}\\n".encode(), None)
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

'''
text = text[:start] + test + text[end:]
text = text.replace("from contextlib import ExitStack, redirect_stdout", "from contextlib import ExitStack, redirect_stdout, redirect_stderr")
path.write_text(text)

replace("instruction.md",
'''The hosted environment checks for a full-width PCIe Gen5 x16 link before the
optimization session starts. Validation on a different local link can still
provide correctness feedback, but reports non-representative timing.''',
'''Full validation requires a full-width PCIe Gen5 x16 link. If that link is
unavailable, validation reports the hardware problem and produces no performance
result.''')

replace("solution/AUTHOR_NOTES.md",
'''- Setup consistency: a short-lived healthcheck queries the assigned CUDA device
  and requires the same Gen5 x16 link as protected timing, before the agent and
  CPU evaluator start. It creates no context or device allocation. It accepts
  both ordinary and VM-like PCI addresses. Provider replacement of a failed
  healthcheck has not been tested; no guaranteed host replacement is claimed.''',
'''- Setup consistency: the healthcheck checks installed worker/interface files
  only. CUDA and link admission run in both trusted evaluators before submitted
  compilation or timing. A non-Gen5 host writes the existing protected
  environment_unsupported.json with its reason and no reward, using the current
  documented fresh-host handling. This replaces the new startup link gate that
  ended two evaluations as HealthcheckError in collection 41347146352. Those
  failures had three checks in one sandbox, not verified host replacement.
  This does not claim that every agent session starts on a Gen5 host; that
  requested pre-session guarantee remains a limitation to disclose in review.''')

replace("solution/reference/TMA_NOTES.md",
'''proposal geometry, no additional GPU scratch or host ABI. The setup healthcheck
enforces the existing Gen5 x16 evaluation requirement before a session starts;
it does not select a PCI address, VM class or measured performance.''',
'''proposal geometry, no additional GPU scratch or host ABI. The setup healthcheck
checks installed files only. Both full validators enforce the same Gen5 x16
admission before submitted compilation or timing; no PCI address, VM class or
measured performance selects a host.''')

replace("solution/REVIEW_REPAIR.md",
'''| Agent starts on a non-representative Gen4 link | Setup healthcheck checks CUDA-assigned device zero and exact Gen5 x16 before the agent session. It creates no context or allocation and exits before validation starts. Both VM-like and ordinary PCI addresses are accepted if the link matches. | CPU device/sysfs doubles test admission and refusal. Hosted replacement after a failed healthcheck is not established. |''',
'''| Non-representative link / failed startup check | Startup checks installed files only. Both validators use guarded pre-test Gen5 x16 admission. Hardware refusal writes the existing environment_unsupported.json with a reason and no reward. The new startup gate caused HealthcheckError in two evaluations of 41347146352 and did not obtain a replacement host. | CPU integration tests exercise both actual main/report paths with mocked hardware. This is pre-test admission, not proof of pre-session host replacement; the distinction is disclosed for review. |''')

results = TASK / "solution/REFERENCE_RESULTS.md"
body = results.read_text()
intro = '''## Admission repair after the 07b45221b result

The kernel, fixed plan, strong baseline, all 24 equal weights and all fifteen
large cases are unchanged from 07b45221b. Collection 41347146352 completed
Validation 2 at 1.0218750478x, Validation 3 at 1.0252619044x and Test 3 at
1.0329291039x. Each completed evaluation improved all 24 cases and passed all
fourteen controls. Validation 1 and Test 2 ended at the added healthcheck;
Test 1 did not start. The collection is failure and the missing results remain
missing. Its artifact 13099782816 SHA256 is
6962fd5e246230ee2b73097100789b799c1558854a4c6b0abc8b4d560b5379c7.

The repair removes GPU/link discovery from startup health, makes public
validation enforce the same guarded Gen5 x16 admission as protected evaluation,
and retains hardware-refusal reasons in the existing pre-test report path.
No hosted run measures this admission repair. It does not enlarge the measured
2.19--3.29 percent optimization range or close the headroom finding. The previous
sections below retain the source revisions they describe.

'''
assert body.startswith("# Reference evidence\n\n")
results.write_text(body.replace("# Reference evidence\n\n", "# Reference evidence\n\n"+intro, 1))

print("Prepared staged admission repair; repository worktree not changed.")
