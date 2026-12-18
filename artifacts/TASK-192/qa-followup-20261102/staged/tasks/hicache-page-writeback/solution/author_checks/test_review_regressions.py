"""Acceptance, timeout and real CPU IPC/oracle regressions from implementation QA."""
import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "environment/workspace/runtime"))
import evaluate
import fixtures
from plan import InvalidSubmission, read_submission, summary_diagnostics
from transport import BulkTransport


class SubmissionNotes(unittest.TestCase):
    def test_notes_and_unused_files_cannot_invalidate_valid_compiler_inputs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            starter = TASK / "environment/workspace/starter"
            for name in ("kernels.cu", "plan.json"):
                (root / name).write_bytes((starter / name).read_bytes())
            original = read_submission(root)
            (root / "README.md").write_bytes(b"\xff" * (5 << 20))
            (root / "experiment.py").write_text("not compiled")
            (root / "notes").mkdir()
            (root / "summary.md").write_text("## Submitted Solution\n## Experiments:\n")
            self.assertEqual(read_submission(root), original)
            self.assertTrue(summary_diagnostics(root)["summary_headings_ok"])
            (root / "summary.md").write_bytes(b"\xff")
            self.assertEqual(read_submission(root), original)
            self.assertFalse(summary_diagnostics(root)["summary_readable"])

    def test_required_compiler_inputs_still_reject_symlinks_and_abi_override(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "kernels.cu").symlink_to(TASK / "environment/workspace/starter/kernels.cu")
            with self.assertRaises(InvalidSubmission):
                read_submission(root)
            (root / "kernels.cu").unlink()
            (root / "writeback_abi.cuh").write_text("replacement")
            with self.assertRaises(InvalidSubmission):
                read_submission(root)

    def test_quick_contains_large_feedback_without_changing_full_weights(self):
        full, quick = fixtures.cases(), fixtures.cases(True)
        self.assertEqual(sum(c[4] for c in full), 24)
        self.assertTrue(any(c[:3] == (64, 1024, 64) and c[4] for c in full))
        self.assertEqual(sum(c[4] for c in quick), 4)
        self.assertTrue(any(c[:3] == (32, 1024, 16) and c[4] for c in quick))
        self.assertTrue(any(c[:3] == (64, 1024, 64) and c[4] for c in quick))
        self.assertTrue(all(c[3] == "scattered" for c in quick if c[4]))


class Deadlines(unittest.TestCase):
    def worker(self, candidate):
        worker = evaluate.Worker.__new__(evaluate.Worker)
        worker.candidate_phase = candidate
        worker.deadline = time.monotonic() - 1
        worker.operation_deadline = None
        return worker

    def test_global_deadline_in_candidate_phase_does_not_blame_trusted_overhead(self):
        with self.assertRaises(evaluate.EnvironmentFailure):
            self.worker(True).wait_io(False, 30)

    def test_global_deadline_in_trusted_phase_is_environment_failure(self):
        with self.assertRaises(evaluate.EnvironmentFailure):
            self.worker(False).wait_io(False, 30)

    def test_slow_submission_budget_overrun_is_invalid_even_during_inspection(self):
        worker = self.worker(False)
        worker.execution_budget = {"started": time.monotonic() - 100, "candidate_seconds": 80}
        with self.assertRaisesRegex(InvalidSubmission, "predominantly"):
            worker.wait_io(False, 30)

    def test_trusted_overhead_budget_overrun_remains_environment_failure(self):
        worker = self.worker(False)
        worker.execution_budget = {"started": time.monotonic() - 100, "candidate_seconds": 1}
        with self.assertRaises(evaluate.EnvironmentFailure):
            worker.wait_io(False, 30)

    def test_call_deadline_does_not_reset_on_partial_io(self):
        worker = self.worker(True)
        worker.deadline = time.monotonic() + 100
        worker.operation_deadline = time.monotonic() - 1
        with self.assertRaises(InvalidSubmission):
            worker.wait_io(False, 30)

    def test_global_budget_counts_the_active_call_before_finally_runs(self):
        worker = self.worker(True)
        now = time.monotonic()
        worker.execution_budget = {"started": now - 100, "candidate_seconds": 40}
        worker.operation_started = now - 20
        worker.operation_deadline = now + 10
        with self.assertRaisesRegex(InvalidSubmission, "predominantly"):
            worker.wait_io(False, 30)

    def test_select_timeout_rechecks_which_deadline_actually_expired(self):
        worker = self.worker(True)
        worker.deadline = 101.
        worker.operation_deadline = 130.
        worker.operation_started = 100.
        worker.execution_budget = {"started": 0., "candidate_seconds": 0.}
        worker.active_io = False
        worker.input, worker.output = 100, 101
        with mock.patch.object(evaluate.time, "monotonic", side_effect=[100., 102.]), \
             mock.patch.object(evaluate.io_select, "select", return_value=([], [], [])):
            with self.assertRaises(evaluate.EnvironmentFailure):
                worker.wait_io(False, 30)


class TransportOracle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="hicache-cpu-peer-")
        cls.peer = Path(cls.temp.name) / "peer"
        subprocess.run(["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror",
                        str(Path(__file__).with_name("cpu_transport_worker.cpp")),
                        "-o", str(cls.peer)], check=True)
        library = Path(cls.temp.name)/"native_io.so"
        subprocess.run(["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-shared", "-fPIC", str(TASK/"tests/runtime/native_io.cpp"),
                        "-o", str(library)], check=True)
        cls.native_io = evaluate.NativeRoundtrip(library)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    @contextlib.contextmanager
    def worker(self, fault="correct"):
        popen = subprocess.Popen
        def launch(args, **kwargs):
            kwargs.pop("preexec_fn")
            kwargs["start_new_session"] = True
            return popen([str(self.peer), *args[1:]], **kwargs)
        settings = {"call_timeout_seconds": 30, "io_timeout_seconds": 30}
        with mock.patch.object(evaluate.subprocess, "Popen", side_effect=launch), \
             mock.patch.object(evaluate, "NativeRoundtrip", return_value=self.native_io):
            worker = evaluate.Worker(2, 8, "baseline", fault, Path(self.temp.name),
                                     settings, time.monotonic() + 60)
        try:
            yield worker
        finally:
            worker.close()

    def test_full_checks_accept_indexed_copy_and_fresh_reset_on_each_call(self):
        plan = json.loads((TASK / "environment/workspace/starter/plan.json").read_text())
        with self.worker() as worker:
            for seed, count, mode in ((123, 3, "boundary"), (456, 0, "contiguous"), (789, 4, "scattered")):
                fixture = fixtures.make_fixture(2, 8, count, mode, seed, 0)
                for module in (0, 1, 1, 0):
                    worker.prepare(fixture)
                    self.assertGreater(worker.timed_call(module, plan, count), 0)
                    self.assertEqual(worker.inspect(fixture)["chunks"], 1)
            self.assertEqual(len(worker.diagnostics()["ipc_roundtrip_seconds"]), 7)

    def test_snapshot_detects_selected_unselected_source_and_no_copy_faults(self):
        plan = json.loads((TASK / "environment/workspace/starter/plan.json").read_text())
        for fault in ("selected", "unselected", "source", "no-copy"):
            with self.subTest(fault=fault), self.worker(fault) as worker:
                fixture = fixtures.make_fixture(2, 8, 3, "boundary", 321, 0)
                # A correct prior baseline cannot make a later no-copy pass.
                worker.prepare(fixture)
                worker.timed_call(0, plan, 3)
                worker.inspect(fixture)
                worker.prepare(fixture)
                worker.timed_call(1, plan, 3)
                with self.assertRaises(InvalidSubmission):
                    worker.inspect(fixture)

    def test_reused_storage_resets_both_calls_through_cpu_ipc(self):
        plan = json.loads((TASK / "environment/workspace/starter/plan.json").read_text())
        storage = {}
        with self.worker() as worker:
            for seed, count in ((2341, 3), (2342, 1), (2343, 4)):
                fixture = fixtures.make_fixture(2, 8, count, "scattered", seed, 0, storage=storage)
                worker.stage(fixture)
                for module in (0, 1):
                    worker.prepare(fixture)
                    worker.timed_call(module, plan, count)
                    self.assertEqual(worker.inspect(fixture)["chunks"], 1)

    def test_reused_storage_still_rejects_no_copy_after_a_correct_baseline(self):
        plan = json.loads((TASK / "environment/workspace/starter/plan.json").read_text())
        storage = {}
        with self.worker("no-copy") as worker:
            for seed in (3451, 3452):
                fixture = fixtures.make_fixture(2, 8, 3, "scattered", seed, 0, storage=storage)
                worker.stage(fixture)
                worker.prepare(fixture)
                worker.timed_call(0, plan, 3)
                worker.inspect(fixture)
                worker.prepare(fixture)
                worker.timed_call(1, plan, 3)
                with self.assertRaises(InvalidSubmission):
                    worker.inspect(fixture)

    def test_input_is_read_only_to_worker_and_sizes_are_sealed(self):
        with contextlib.closing(BulkTransport(4096)) as transport:
            with self.assertRaises(OSError):
                os.write(transport.worker_input_fd, b"x")
            for fd in (transport.input_fd, transport.snapshot_fd):
                with self.assertRaises(OSError):
                    os.ftruncate(fd, 1)

    def test_armed_call_deadline_covers_silence_and_partial_response(self):
        plan = json.loads((TASK / "environment/workspace/starter/plan.json").read_text())
        original = os.sched_getaffinity(0)
        for fault in ("delay", "partial"):
            with self.worker(fault) as worker:
                self.assertNotEqual(os.sched_getaffinity(0), os.sched_getaffinity(worker.process.pid))
                worker.prepare(fixtures.make_fixture(2, 8, 1, "boundary", 192, 0))
                worker.settings["call_timeout_seconds"] = 0.05
                with self.assertRaises(InvalidSubmission):
                    worker.timed_call(1, plan, 1)
                self.assertFalse(worker.active_io)
                self.assertIsNone(worker.operation_deadline)
            self.assertEqual(os.sched_getaffinity(0), original)

    def test_blocking_and_armed_ping_paths_share_the_trusted_worker(self):
        with self.worker() as worker:
            for armed in (False, True, False, True):
                self.assertGreater(worker.timed_protocol(b"PING\n", False, b"PONG\n", armed), 0)
            self.assertEqual(len(worker.diagnostics()["blocking_ipc_roundtrip_seconds"]), 7)

    def test_native_roundtrip_keeps_external_elapsed_time_and_cpu_observations(self):
        with self.worker() as worker:
            elapsed = worker.timed_protocol(b"PING\n",False,b"PONG\n",True)
            observation = worker.last_timing_observation
            self.assertGreater(elapsed,0)
            self.assertEqual(observation["transport"],"native")
            self.assertGreaterEqual(observation["supervisor_cpu_seconds"],0)
            self.assertGreaterEqual(observation["voluntary_switches"],0)
            self.assertGreaterEqual(observation["involuntary_switches"],0)

    def test_worker_delay_is_retained_in_supervisor_wall_time(self):
        plan = json.loads((TASK/"environment/workspace/starter/plan.json").read_text())
        with self.worker("delay") as worker:
            worker.prepare(fixtures.make_fixture(2,8,1,"boundary",192,0))
            elapsed=worker.timed_call(1,plan,1)
            self.assertGreaterEqual(elapsed,.19)
            worker.inspect(worker.loaded_fixture)


if __name__ == "__main__":
    unittest.main()
