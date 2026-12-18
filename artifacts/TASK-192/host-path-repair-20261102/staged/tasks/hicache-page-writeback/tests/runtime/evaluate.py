"""CPU supervisor: source staging, external timing, complete oracle.

No CUDA library is imported into this process. The separately exec'd worker has
UID 2000, no inherited reference mappings, and no access to accepted reports.
"""
from __future__ import annotations

import argparse
import contextlib
import errno
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import pwd
import re
import resource
import secrets
import select as io_select
import signal
import statistics
import subprocess
import sys
import tempfile
import time

from plan import InvalidSubmission, read_submission, select, summary_diagnostics
from transport import BulkTransport
from cpu_placement import choose, core_key
from cpu_bulk import BulkCPU, bulk_cpus
from native_io import NativeRoundtrip

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPORTS = Path("/logs/verifier")
RESULT_WRITER = Path("/opt/hicache/result_writer.py")
UID = 2000
PAGE, TOKENS = 64, 8192


class EnvironmentFailure(Exception):
    pass


class EnvironmentUnsupported(EnvironmentFailure):
    """Pre-test admission found a node that cannot run this evaluation."""


class MeasurementUnstable(EnvironmentFailure):
    """Checked measurements failed stability and provide no performance result."""


def require_gen5_x16(probes, *, development_only=False):
    """Admit only the measured GPU's full-width Gen5 PCIe host class."""
    if len(probes) != 8:
        raise EnvironmentUnsupported("GPU PCIe link admission is incomplete")
    pci_addresses = set()
    observed_links = set()
    for probe in probes:
        receipts = [line.removeprefix("PLACEMENT ") for line in probe["guard_log"].splitlines()
                    if line.startswith("PLACEMENT ")]
        if len(receipts) != 1:
            raise EnvironmentUnsupported(f"GPU PCIe link receipt unavailable ({probe['probe']})")
        try:
            placement = json.loads(receipts[0])
            pci = placement["pci"]
            speed = placement["pcie_link_speed"]
            width = placement["pcie_link_width"]
            observation = placement.get("pcie_link_observation")
        except (ValueError, TypeError, KeyError) as exc:
            raise EnvironmentUnsupported(f"GPU PCIe link receipt malformed ({probe['probe']})") from exc
        if not isinstance(pci, str) or not pci:
            raise EnvironmentUnsupported(f"GPU PCIe device identity unavailable ({probe['probe']})")
        if not isinstance(speed, str) or not isinstance(width, str):
            raise EnvironmentUnsupported(f"GPU PCIe link receipt malformed ({probe['probe']})")
        probe["pcie_link"] = {"pci": pci, "speed": speed, "width": width}
        pci_addresses.add(pci)
        observed_links.add((speed, width))
        if observation != "after_trusted_d2h_warmup":
            raise EnvironmentUnsupported("GPU PCIe link receipt was not refreshed after trusted activation")
        development_link = development_only and speed == "16.0 GT/s PCIe" and width == "16"
        if (speed != "32.0 GT/s PCIe" or width != "16") and not development_link:
            raise EnvironmentUnsupported(
                f"GPU PCIe Gen5 x16 required; {probe['probe']} observed {speed!r} x{width!s}")
    if len(pci_addresses) != 1:
        raise EnvironmentUnsupported("GPU PCIe device changed during admission")
    if len(observed_links) != 1:
        raise EnvironmentUnsupported("GPU PCIe link changed during admission")
    return observed_links == {("32.0 GT/s PCIe", "16")}


def preflight_memory(directory, deadline, *, development_only=False):
    """No submitted module is loaded. An expected fault gets a fresh process."""
    results = []
    probes = ("mapped", "stack-read", "stack-write", "heap-read", "heap-write",
              "mmap-read", "mmap-write", "mapped")
    for index, kind in enumerate(probes):
        remaining = min(60, deadline - time.monotonic())
        if remaining <= 0:
            raise EnvironmentFailure("Admission probe deadline exceeded")
        log = directory / f"memory-{index}-{kind}.log"
        with log.open("wb") as stream:
            process = subprocess.Popen(["/opt/hicache/worker", "--memory-probe", kind],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=stream,
                cwd="/", env=child_environment(), close_fds=True, preexec_fn=child_limits)
            try:
                output, _ = process.communicate(timeout=remaining)
            except subprocess.TimeoutExpired as exc:
                stop_process(process)
                raise EnvironmentFailure(f"Memory admission probe timed out: {kind}") from exc
        detail = log.read_text(errors="replace")
        if process.returncode == 78:
            raise EnvironmentUnsupported(f"Memory admission refused ({kind}): {detail[-16000:]}")
        expected = f"MEMORY_PROBE {kind} {'allowed' if kind == 'mapped' else 'blocked'}\n".encode()
        if process.returncode or output != expected:
            raise EnvironmentFailure(f"Memory admission failed ({kind}, exit={process.returncode}): "
                                     f"{detail[-16000:]} {output[-1024:]!r}")
        results.append({"probe": kind, "outcome": "allowed" if kind == "mapped" else "blocked",
                        "guard_log": detail})
    require_gen5_x16(results, development_only=development_only)
    return results


def child_limits(compiler=False):
    """Called before exec; never starts Python submission code."""
    os.setsid()
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_NOFILE, (128, 128))
    resource.setrlimit(resource.RLIMIT_NPROC, (256, 256))
    resource.setrlimit(resource.RLIMIT_FSIZE, (64 << 20, 64 << 20))
    if compiler:
        resource.setrlimit(resource.RLIMIT_AS, (8 << 30, 8 << 30))
        resource.setrlimit(resource.RLIMIT_CPU, (300, 300))
    os.setgroups([])
    os.setgid(pwd.getpwuid(UID).pw_gid)
    os.setuid(UID)


def child_environment():
    # Do not inherit preload hooks, Python paths, CUDA injection paths, or tokens.
    env = {"PATH": "/usr/local/cuda/bin:/usr/bin:/bin", "LANG": "C.UTF-8",
           "HOME": "/home/submission", "CUDA_MODULE_LOADING": "EAGER",
           "OMP_NUM_THREADS": "1"}
    # Preserve the provider's visibility restriction, never expand it.
    if "CUDA_VISIBLE_DEVICES" in os.environ:
        env["CUDA_VISIBLE_DEVICES"] = os.environ["CUDA_VISIBLE_DEVICES"]
    return env


def stop_process(process):
    if process.poll() is None:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired as exc:
        raise EnvironmentFailure("Worker did not terminate; stop the evaluation process") from exc


def compile_sources(files, directory, settings, label):
    directory.mkdir(mode=0o755)
    source = directory / "source"
    output = directory / "output"
    source.mkdir(mode=0o755)
    output.mkdir(mode=0o700)
    os.chown(output, UID, pwd.getpwuid(UID).pw_gid)
    for name, content in files.items():
        if name == "kernels.cu" or name.endswith(".cuh"):
            (source / name).write_text(content, encoding="utf-8")
            (source / name).chmod(0o444)
    (source / "writeback_abi.cuh").write_bytes((ROOT / "writeback_abi.cuh").read_bytes())
    (source / "writeback_abi.cuh").chmod(0o444)
    log = directory / "compile.log"
    commands = [
        ["/usr/local/cuda/bin/nvcc", "-std=c++17", "-O3", "-arch=compute_90",
         "--ptx", "--relocatable-device-code=false", "-I", str(source),
         str(source / "kernels.cu"), "-o", str(output / "kernel.ptx")],
        ["/usr/local/cuda/bin/ptxas", "-O3", "-arch=sm_90", str(output / "kernel.ptx"),
         "-o", str(output / "kernel.cubin")],
    ]
    deadline = time.monotonic() + settings["build_timeout_seconds"]
    with log.open("wb") as stream:
        for index, command in enumerate(commands):
            if index:
                ptx = (output / "kernel.ptx").read_text()
                # Unresolved device runtime entrypoints (malloc, printf, child
                # launch, etc.) are outside the source-only kernel contract.
                if re.search(r"(?m)^\s*\.extern\s", ptx):
                    raise InvalidSubmission("External device runtime symbols are unsupported")
                if re.search(r"(?m)^\s*(?:(?:\.visible|\.weak)\s+)?\.(?:global|const)\b", ptx):
                    raise InvalidSubmission("Module-level device storage is unsupported; use supplied scratch")
            try:
                process = subprocess.Popen(command, cwd=output, stdin=subprocess.DEVNULL,
                                           stdout=stream, stderr=stream, close_fds=True,
                                           env=child_environment(),
                                           preexec_fn=lambda: child_limits(compiler=True))
            except OSError as exc:
                raise EnvironmentFailure(f"Compiler unavailable: {exc}") from exc
            try:
                code = process.wait(timeout=max(0.01, deadline - time.monotonic()))
            except subprocess.TimeoutExpired as exc:
                stop_process(process)
                raise InvalidSubmission("Device compilation exceeded its build limit") from exc
            if code:
                raise InvalidSubmission(f"Device compilation failed; see {label}-compile.log")
    destination = directory / "module.cubin"
    destination.write_bytes((output / "kernel.cubin").read_bytes())
    destination.chmod(0o444)
    return destination


class Worker:
    def __init__(self, l, d, baseline, candidate, directory, settings, deadline):
        self.l, self.d = l, d
        self.settings, self.deadline = settings, deadline
        self.candidate_phase = False
        self.operation_deadline = None
        self.operation_started = None
        self.active_io = False
        self.original_affinity = None
        self.timing_placement = None
        self.transport = None
        self.bulk = None
        self.loaded_fixture = None
        self.native_io = None
        self.execution_budget = {"started": time.monotonic(), "candidate_seconds": 0.0}
        self.stderr_path = directory / f"worker-{l}-{d}.log"
        self.stderr = self.stderr_path.open("ab")
        try:
            self.transport = BulkTransport(TOKENS * l * d * 2)
            self.process = subprocess.Popen(
                ["/opt/hicache/worker", str(l), str(d), str(baseline), str(candidate),
                 str(self.transport.worker_input_fd), str(self.transport.snapshot_fd)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.stderr,
                bufsize=0, cwd="/", env=child_environment(), close_fds=True,
                preexec_fn=child_limits,
                pass_fds=(self.transport.worker_input_fd, self.transport.snapshot_fd))
            self.input = self.process.stdin.fileno()
            self.output = self.process.stdout.fileno()
            os.set_blocking(self.input, False)
            os.set_blocking(self.output, False)
            ready = self.line()
            if not ready.startswith(b"READY guarded 0 "):
                raise EnvironmentFailure("Worker did not establish the required memory access boundary")
            self.device = ready.decode().strip()
            if settings.get("timing_mode", "armed") == "armed":
                self.native_io = NativeRoundtrip()
                original = os.sched_getaffinity(0)
                worker_available = os.sched_getaffinity(self.process.pid)
                supervisor_cpu, worker_cpu = choose(original, worker_available)
                self.send(f"PIN {worker_cpu}\n".encode())
                if self.line() != b"PINNED\n":
                    raise EnvironmentFailure("Worker CPU placement failed")
                self.original_affinity = original
                os.sched_setaffinity(0, {supervisor_cpu})
                self.timing_placement = {"supervisor_cpu": supervisor_cpu, "worker_cpu": worker_cpu,
                    "supervisor_core": core_key(supervisor_cpu), "worker_core": core_key(worker_cpu)}
                available = original & worker_available
                self.bulk = BulkCPU(bulk_cpus(available, (supervisor_cpu, worker_cpu)))
                self.transport.bulk = self.bulk
            elif settings["timing_mode"] != "blocking":
                raise EnvironmentFailure("Unknown trusted timing mode")
            self.blocking_ping_seconds = []
            self.ping_seconds = []
            for _ in range(9):
                self.blocking_ping_seconds.append(self.timed_protocol(b"PING\n", False, b"PONG\n", armed=False))
                self.ping_seconds.append(self.timed_protocol(b"PING\n", False, b"PONG\n"))
            self.blocking_ping_seconds = self.blocking_ping_seconds[2:]
            self.ping_seconds = self.ping_seconds[2:]
        except BaseException:
            if self.bulk:
                self.bulk.close()
            self.restore_affinity()
            if hasattr(self, "process"):
                stop_process(self.process)
            self.stderr.close()
            if self.transport:
                self.transport.close()
            raise

    def failure(self, text):
        detail = self.stderr_path.read_text(errors="replace")[-8000:]
        if "CANDIDATE:" in detail or (self.candidate_phase and self.process.poll() == 2):
            raise InvalidSubmission(f"{text}: {detail}")
        raise EnvironmentFailure(f"{text}: {detail}")

    def raise_timeout(self, now):
        if self.operation_deadline is not None and now >= self.operation_deadline:
            if self.candidate_phase:
                raise InvalidSubmission("Candidate exceeded the per-call time limit")
            raise EnvironmentFailure("Baseline operation exceeded the per-call time limit")
        if now >= self.deadline:
            budget = getattr(self, "execution_budget", None)
            running = (max(0.0, now - self.operation_started)
                       if self.candidate_phase and getattr(self, "operation_started", None) is not None else 0.0)
            if (budget and budget["candidate_seconds"] + running >
                    .5 * (now - budget["started"])):
                raise InvalidSubmission("Full-validation budget exhausted predominantly by submitted execution")
            raise EnvironmentFailure("Full validation deadline exceeded during trusted overhead")
        if self.candidate_phase:
            raise InvalidSubmission("Candidate failed to complete within the operation limit")
        raise EnvironmentFailure("Trusted worker preparation/baseline operation timed out")

    def wait_io(self, writing, timeout):
        now = time.monotonic()
        remaining = min(timeout, self.deadline - now)
        if self.operation_deadline is not None:
            remaining = min(remaining, self.operation_deadline - now)
        if remaining <= 0:
            self.raise_timeout(now)
        if getattr(self, "active_io", False):
            return  # Continue nonblocking I/O against the same absolute deadline.
        readable, writable, _ = io_select.select(
            [] if writing else [self.output], [self.input] if writing else [], [], remaining)
        if not (readable or writable):
            self.raise_timeout(time.monotonic())

    def send(self, data):
        view = memoryview(data).cast("B")
        while len(view):
            self.wait_io(True, self.settings["io_timeout_seconds"])
            try:
                count = os.write(self.input, view[:1 << 20])
            except BlockingIOError:
                continue
            except BrokenPipeError:
                self.failure("Worker closed input")
            view = view[count:]

    def receive(self, size, timeout=None):
        timeout = self.settings["io_timeout_seconds"] if timeout is None else timeout
        result = bytearray(size)
        view = memoryview(result)
        offset = 0
        end = time.monotonic() + timeout
        while offset < size:
            self.wait_io(False, end - time.monotonic())
            try:
                data = os.read(self.output, min(size - offset, 1 << 20))
            except BlockingIOError:
                continue
            if not data:
                # The worker's stderr precedes process exit; briefly reap to
                # classify candidate faults without trusting a device timestamp.
                with contextlib.suppress(subprocess.TimeoutExpired):
                    self.process.wait(timeout=1)
                self.failure("Worker ended before completing the response")
            view[offset:offset + len(data)] = data
            offset += len(data)
        return result

    def line(self, timeout=None):
        result = bytearray()
        end = time.monotonic() + (timeout or self.settings["io_timeout_seconds"])
        while len(result) <= 1024:
            result.extend(self.receive(1, max(0.001, end - time.monotonic())))
            if result.endswith(b"\n"):
                return bytes(result)
            if time.monotonic() >= end:
                self.failure("Response deadline exceeded")
        self.failure("Malformed worker response")

    def stage(self, fixture):
        self.candidate_phase = False
        # Stage immutable CPU input ONCE before either member of a pair.
        # Both calls then execute the same worker-side reset. This keeps
        # oracle construction/input copying out of either call's preparation.
        self.loaded_fixture = None
        fixture.expected
        self.transport.load(fixture)
        self.loaded_fixture = fixture

    def prepare(self, fixture):
        self.candidate_phase = False
        # Direct author tools may call prepare without an explicit pair stage.
        # The official loops always stage first, before entering either order.
        if self.loaded_fixture is not fixture:
            self.stage(fixture)
        self.send(f"PREPARE {len(fixture.src_pages)}\n".encode())
        self.send(fixture.src_pages)
        self.send(fixture.dst_pages)
        if self.line() != b"PREPARED\n":
            self.failure("Preparation failed")

    def timed_call(self, module, plan, pages):
        # Geometry selection/serialization are not GPU write-back work. Keep
        # the external clock, request release and all CUDA launch/copy work.
        execution = select(plan, self.l, self.d, pages)
        form = int(execution["form"] == "staged")
        command = (f"RUN {module} {form} {execution['blocks']} {execution['threads']} "
                   f"{execution.get('chunk_pages', 1)} {execution.get('slots', 1)} "
                   f"{execution['entry']}\n").encode()
        return self.timed_protocol(command, bool(module))

    def timed_protocol(self, command, candidate, response=b"DONE\n", armed=None):
        bulk = getattr(self, "bulk", None)
        if bulk is not None:
            bulk.assert_idle()
        if armed is None:
            armed = self.settings.get("timing_mode", "armed") == "armed"
        if armed:
            # ARM performs a neutral GPU/PCIe wakeup on trusted scratch before
            # timing. It receives neither RUN nor candidate arguments.
            self.candidate_phase = False
            self.send(b"ARM\n")
            if self.line() != b"ARMED\n":
                self.failure("Worker readiness protocol failed")
        self.candidate_phase = candidate
        self.operation_started = time.monotonic()
        self.operation_deadline = self.operation_started + self.settings["call_timeout_seconds"]
        self.active_io = armed
        cpu_before = resource.getrusage(resource.RUSAGE_THREAD)
        start = time.perf_counter_ns()
        try:
            native = getattr(self, "native_io", None)
            if armed and native is not None:
                try:
                    received = native.exchange(self.input, self.output, command, len(response),
                                               min(self.deadline, self.operation_deadline))
                except TimeoutError:
                    self.raise_timeout(time.monotonic())
                except OSError as exc:
                    if exc.errno == errno.EPIPE:
                        with contextlib.suppress(subprocess.TimeoutExpired):
                            self.process.wait(timeout=1)
                    self.failure(f"Native completion I/O failed ({exc.errno})")
            else:
                self.send(command)
                received = self.receive(len(response), self.settings["call_timeout_seconds"])
            if received != response:
                self.failure("Completion protocol failed")
            elapsed = (time.perf_counter_ns() - start) / 1e9
        finally:
            if candidate:
                self.execution_budget["candidate_seconds"] += (time.perf_counter_ns() - start) / 1e9
            cpu_after = resource.getrusage(resource.RUSAGE_THREAD)
            self.last_timing_observation = {
                "supervisor_cpu_seconds": ((cpu_after.ru_utime - cpu_before.ru_utime)
                                           + (cpu_after.ru_stime - cpu_before.ru_stime)),
                "voluntary_switches": cpu_after.ru_nvcsw - cpu_before.ru_nvcsw,
                "involuntary_switches": cpu_after.ru_nivcsw - cpu_before.ru_nivcsw,
                "transport": "native" if armed and getattr(self, "native_io", None) is not None else "python"}
            self.operation_deadline = None
            self.operation_started = None
            self.active_io = False
        if not math.isfinite(elapsed) or elapsed <= 0:
            raise EnvironmentFailure("Invalid supervisor clock reading")
        return elapsed

    def link_reference(self, pages, warmups=2, repetitions=5):
        timings = []
        for repetition in range(warmups + repetitions):
            self.candidate_phase = False
            self.send(f"LINK_PREPARE {pages}\n".encode())
            if self.line() != b"PREPARED\n":
                raise EnvironmentFailure("Contiguous-copy preparation failed")
            seconds = self.timed_protocol(b"LINK_RUN\n", False)
            self.send(b"LINK_INSPECT\n")
            if self.line() != b"LINK_VALID 1\n":
                raise EnvironmentFailure("Contiguous-copy correctness failed")
            if repetition >= warmups:
                timings.append(seconds)
        self.send(b"LINK_RELEASE\n")
        if self.line() != b"RELEASED\n":
            raise EnvironmentFailure("Contiguous-copy buffer release failed")
        payload = 2 * pages * PAGE * self.l * self.d * 2
        return {"payload_bytes": payload, "seconds": timings,
                "median_seconds": statistics.median(timings),
                "payload_gbps": payload / statistics.median(timings) / 1e9}

    def inspect(self, fixture):
        import numpy as np
        from bytecheck import equal
        started = time.monotonic()
        self.candidate_phase = False  # snapshot/checking time is trusted overhead
        self.send(b"INSPECT\n")
        parts = self.line().decode().split()
        if len(parts) != 4 or parts[0] != "SNAPSHOT":
            self.failure("Invalid snapshot response")
        if parts[1] != "1":
            raise InvalidSubmission("A guard, source pointer table, or index was modified")
        snapshotted = time.monotonic()
        offset = 0
        comparisons = []
        for kv in range(2):
            actual = np.ndarray((TOKENS, self.l, self.d), dtype="<u2",
                                buffer=self.transport.snapshot, offset=offset)
            offset += TOKENS * self.l * self.d * 2
            comparisons.append((actual, fixture.expected[kv]))
        layer_bytes = TOKENS * self.d * 2
        for kv in range(2):
            actual = np.ndarray((self.l, TOKENS, self.d), dtype="<u2",
                                buffer=self.transport.snapshot, offset=offset)
            offset += self.l * layer_bytes
            comparisons.append((actual, fixture.sources[kv]))
        bulk = getattr(self, "bulk", None)
        results = (bulk.equal_pairs(comparisons) if bulk is not None else
                   [equal(actual, expected) for actual, expected in comparisons])
        for kv in range(2):
            actual = comparisons[kv][0]
            if not results[kv]:
                # Locate failures only on the error path. Successful calls still
                # compare every selected and unselected destination byte.
                for page in range(128):
                    if not equal(actual[page * PAGE:(page + 1) * PAGE],
                                 fixture.expected[kv][page * PAGE:(page + 1) * PAGE]):
                        raise InvalidSubmission(f"Destination mismatch: K/V={kv}, page={page}")
                raise InvalidSubmission(f"Destination changed during inspection: K/V={kv}")
        for kv in range(2):
            actual = comparisons[2 + kv][0]
            if not results[2 + kv]:
                for layer in range(self.l):
                    if not equal(actual[layer], fixture.sources[kv][layer]):
                        raise InvalidSubmission(f"Source modified: K/V={kv}, layer={layer}")
                raise InvalidSubmission(f"Source changed during inspection: K/V={kv}")
        self.last_inspect_cost = {"snapshot_seconds": snapshotted - started,
                                  "oracle_seconds": time.monotonic() - snapshotted}
        return {"copies": int(parts[2]), "chunks": int(parts[3])}

    def diagnostics(self):
        result = {"ipc_roundtrip_seconds": self.ping_seconds, "device": self.device,
                  "blocking_ipc_roundtrip_seconds": self.blocking_ping_seconds,
                  "timing_placement": self.timing_placement,
                  "timing_mode": self.settings.get("timing_mode", "armed")}
        if getattr(self, "bulk", None) is not None:
            result["cpu_bulk"] = self.bulk.diagnostics()
        for line in self.stderr_path.read_text(errors="replace").splitlines():
            for prefix, key in (("PLACEMENT ", "placement"), ("DESTINATION_NUMA ", "destination_numa"),
                                ("CONTEXT ", "cuda_context")):
                if line.startswith(prefix):
                    result[key] = json.loads(line[len(prefix):])
        return result

    def restore_affinity(self):
        if self.original_affinity is not None:
            os.sched_setaffinity(0, self.original_affinity)
            self.original_affinity = None

    def close(self):
        try:
            stop_process(self.process)
        finally:
            if getattr(self, "bulk", None) is not None:
                self.bulk.close()
            self.restore_affinity()
            self.process.stdin.close()
            self.process.stdout.close()
            self.stderr.close()
            self.loaded_fixture = None
            self.transport.close()


def atomic_json(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    temporary.chmod(0o600)
    temporary.replace(path)


def toolchain_info():
    versions = {}
    for tool in ("nvcc", "ptxas"):
        try:
            result = subprocess.run([f"/usr/local/cuda/bin/{tool}", "--version"],
                                    capture_output=True, text=True, timeout=10, env=child_environment())
            if result.returncode:
                raise EnvironmentFailure(f"Cannot record {tool} version (exit {result.returncode})")
            versions[tool] = (result.stdout + result.stderr).strip()
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise EnvironmentFailure(f"Cannot record {tool} version: {exc}") from exc
    return versions


def performance_feedback(result):
    return {key: value for key, value in result.items() if key != "reward"}


def hardware_info():
    result = {}
    for label, command in (("gpu", ["nvidia-smi", "-q"]),
                           ("topology", ["nvidia-smi", "topo", "-m"])):
        try:
            run = subprocess.run(command, capture_output=True, text=True, timeout=15,
                                 env=child_environment())
            result[label] = {"exit": run.returncode, "stdout": run.stdout, "stderr": run.stderr}
        except (OSError, subprocess.TimeoutExpired) as exc:
            result[label] = {"unavailable": str(exc)}
    return result


def run_identity_stability(l, d, pages, baseline, baseline_plan, directory,
                           settings, deadline, report, phase):
    """Execute trusted code in BOTH slots, with no submitted module loaded."""
    from fixtures import make_fixture
    from stability import CONTROL_WARMUPS, summarize_identity
    from timing_stats import pair_count
    from timing_order import balanced_orders
    repetitions = pair_count(settings, 2 * l * d * pages * PAGE * 2)
    label = f"identity-{phase}-{l}-{d}-" + str(len(report.get("stability_controls", [])))
    control_directory = directory / label
    control_directory.mkdir(mode=0o755)
    record = {"L": l, "D": d, "pages": pages, "mapping": "contiguous",
              "phase": phase, "trusted_only": True, "timed_pairs": repetitions,
              "warmup_pairs": [], "pairs": []}
    report.setdefault("stability_controls", []).append(record)
    worker = None
    try:
        worker = Worker(l, d, baseline, baseline, control_directory, settings, deadline)
        order_key = [report.get("fixture_seed", 0), "identity", phase, l, d, pages]
        orders = ([(i % 2, 1 - i % 2) for i in range(CONTROL_WARMUPS)] +
                  balanced_orders(repetitions, order_key + ["timed"]))
        fixture_storage = {}
        for repetition in range(CONTROL_WARMUPS + repetitions):
            seed_material = json.dumps([report.get("fixture_seed", 0), "identity", phase, l, d, pages, repetition]).encode()
            seed = int.from_bytes(hashlib.sha256(seed_material).digest()[:8], "little") & ((1 << 63) - 1)
            fixture = make_fixture(l, d, pages, "contiguous", seed,
                                   report["stability_mapping_bucket"], storage=fixture_storage)
            record["source_seed"] = fixture_storage.get("seed")
            stage_started = time.monotonic()
            worker.stage(fixture)
            stage_seconds = time.monotonic() - stage_started
            order = orders[repetition]
            values = {}
            for module in order:
                worker.prepare(fixture)
                seconds = worker.timed_call(module, baseline_plan, pages)
                checks = worker.inspect(fixture)
                values[str(module)] = {"seconds": seconds, **checks}
                observation = getattr(worker, "last_timing_observation", None)
                if isinstance(observation, dict):
                    values[str(module)]["supervisor_observation"] = observation
            destination = "warmup_pairs" if repetition < CONTROL_WARMUPS else "pairs"
            record[destination].append({"seed": seed, "order": list(order), "runs": values,
                                        "input_stage_seconds": stage_seconds})
            del fixture
            atomic_json(REPORTS / "details.json", report)
        record["worker"] = worker.diagnostics()
        record["summary"] = summarize_identity(record["pairs"], repetitions)
        atomic_json(REPORTS / "details.json", report)
        if not record["summary"]["passed"]:
            raise MeasurementUnstable("Trusted baseline stability failed: " +
                                         "; ".join(record["summary"]["reasons"]))
    except InvalidSubmission as exc:
        raise EnvironmentFailure(f"Trusted identity copy failed: {exc}") from exc
    finally:
        if worker:
            worker.close()
        for log in control_directory.glob("worker-*.log"):
            (REPORTS / (label + "-" + log.name)).write_bytes(log.read_bytes())


def run_evaluation(submission, quick, report):
    # Import runtime dependencies after main has cleared stale result files.
    import numpy as np
    from fixtures import cases, regression_cases, make_fixture
    if os.geteuid() != 0:
        raise EnvironmentFailure("Supervisor requires root to isolate UID 2000; do not run candidates as root")
    try:
        pwd.getpwuid(UID)
    except KeyError as exc:
        raise EnvironmentFailure("Submission account UID 2000 is missing") from exc
    settings = json.loads((HERE / "settings.json").read_text())
    suite = json.loads((HERE / "suite.json").read_text())
    files, candidate_plan = read_submission(submission)
    try:
        baseline_files, baseline_plan = read_submission(ROOT / "starter")
    except InvalidSubmission as exc:
        raise EnvironmentFailure(f"Trusted starter is broken: {exc}") from exc
    from timing_stats import protocol_receipt
    report["timing_protocol"] = protocol_receipt(HERE, settings)
    report["baseline_sha256"] = hashlib.sha256(json.dumps(baseline_files, sort_keys=True).encode()).hexdigest()
    selected_cases = cases(quick)
    primary_case_count = len(selected_cases)
    if not quick:
        selected_cases += regression_cases()
    for l, d, p, _, _ in selected_cases:
        select(candidate_plan, l, d, p)
    report.update(mode="quick" if quick else "full",
                  settings=settings,
                  suite=suite["domain"], cases=[],
                  documentation=summary_diagnostics(submission),
                  submission_sha256=hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest(),
                  cpu_affinity=sorted(os.sched_getaffinity(0)))
    report["timing_representative"] = True
    report["stability_mapping_bucket"] = suite["mapping_bucket"]
    stability_pages = {}
    for l, d, pages, kind, measured in selected_cases:
        if measured:
            stability_pages[l, d] = max(stability_pages.get((l, d), 0), pages)
    report["placement"] = [line for line in Path("/proc/self/status").read_text().splitlines()
                           if line.startswith(("Cpus_allowed_list:", "Mems_allowed_list:"))]
    # Each fixture seed is recorded for replay.
    # Mapping draws respect the declared sampling policy.
    base_seed = int(os.environ.get("SEED", secrets.randbits(64)))
    domain_seed = int.from_bytes(hashlib.sha256(suite["domain"].encode()).digest()[:8], "little")
    rng = np.random.default_rng(np.random.SeedSequence([base_seed, domain_seed]))
    report["fixture_seed"] = base_seed
    report["toolchain"] = toolchain_info()
    report["hardware"] = hardware_info()
    deadline = time.monotonic() + settings["full_timeout_seconds"]
    execution_budget = {"started": time.monotonic(), "candidate_seconds": 0.0}
    with tempfile.TemporaryDirectory(prefix="hicache-") as temp:
        directory = Path(temp)
        directory.chmod(0o711)
        try:
            report["memory_admission"] = preflight_memory(directory, deadline, development_only=quick)
            report["timing_representative"] = require_gen5_x16(
                report["memory_admission"], development_only=quick)
            if not report["timing_representative"]:
                report["pcie_link_warning"] = (
                    "Gen4 x16: quick development feedback only; full validation requires Gen5 x16")
        finally:
            for log in directory.glob("memory-*.log"):
                (REPORTS / log.name).write_bytes(log.read_bytes())
        try:
            baseline = compile_sources(baseline_files, directory / "baseline", settings, "baseline")
        except InvalidSubmission as exc:
            raise EnvironmentFailure(f"Trusted baseline build failed: {exc}") from exc
        finally:
            log = directory / "baseline" / "compile.log"
            if log.exists():
                (REPORTS / "baseline-compile.log").write_bytes(log.read_bytes())
        try:
            candidate = compile_sources(files, directory / "candidate", settings, "candidate")
        finally:
            log = directory / "candidate" / "compile.log"
            if log.exists():
                (REPORTS / "candidate-compile.log").write_bytes(log.read_bytes())
        worker = None
        geometry = None
        active_stability = None
        try:
            for case_index, (l, d, pages, kind, measured) in enumerate(selected_cases):
                if geometry != (l, d):
                    if worker:
                        worker.close()
                        worker = None
                    if active_stability is not None:
                        run_identity_stability(*active_stability, baseline, baseline_plan,
                                               directory, settings, deadline, report, "after")
                        active_stability = None
                    if measured and not quick:
                        active_stability = (l, d, stability_pages[l, d])
                        run_identity_stability(*active_stability, baseline, baseline_plan,
                                               directory, settings, deadline, report, "before")
                    worker = Worker(l, d, baseline, candidate, directory, settings, deadline)
                    worker.execution_budget = execution_budget
                    geometry = (l, d)
                record = {"L": l, "D": d, "pages": pages, "mapping": kind,
                          "measured": measured, "scored": measured and case_index < primary_case_count,
                          "role": ("regression" if case_index >= primary_case_count else
                                   "performance" if measured else "correctness"),
                          "warmup_pairs": [], "pairs": [], "device": worker.device}
                report["cases"].append(record)
                from timing_stats import pair_count, summarize_pairs
                from timing_order import balanced_orders
                repetitions = (4 if quick else pair_count(settings, 2 * l * pages * PAGE * d * 2,
                                         regression=record["role"] == "regression")) if measured else 1
                warmups = settings["warmup_pairs"] if measured else 0
                order_key = [report.get("fixture_seed", 0), l, d, pages, kind]
                orders = ([(i % 2, 1 - i % 2) for i in range(warmups)] +
                          balanced_orders(repetitions, order_key + ["timed"], allow_single=not measured))
                fixture_storage = {}
                for repetition in range(warmups + repetitions):
                    seed = int(rng.integers(0, 2**63))
                    fixture = make_fixture(l, d, pages, kind, seed, suite["mapping_bucket"], storage=fixture_storage)
                    record["source_seed"] = fixture_storage.get("seed")
                    stage_started = time.monotonic()
                    worker.stage(fixture)
                    stage_seconds = time.monotonic() - stage_started
                    order = orders[repetition]
                    values = {}
                    preparation = time.monotonic()
                    for module in order:
                        prepare_start = time.monotonic()
                        worker.prepare(fixture)
                        prepare_seconds = time.monotonic() - prepare_start
                        try:
                            seconds = worker.timed_call(module, candidate_plan if module else baseline_plan, pages)
                            inspect_start = time.monotonic()
                            diagnostics = worker.inspect(fixture)
                        except InvalidSubmission as exc:
                            if module == 0:
                                raise EnvironmentFailure(f"Baseline correctness/execution failure: {exc}") from exc
                            raise
                        values[str(module)] = {"seconds": seconds,
                            "payload_gbps": (2 * l * pages * PAGE * d * 2) / seconds / 1e9,
                            "prepare_seconds": prepare_seconds,
                            "inspect_seconds": time.monotonic() - inspect_start, **diagnostics,
                            **getattr(worker, "last_inspect_cost", {})}
                        observation = getattr(worker, "last_timing_observation", None)
                        if isinstance(observation, dict):
                            values[str(module)]["supervisor_observation"] = observation
                    record["worker"] = worker.diagnostics()
                    record["last_pair_wall_seconds"] = time.monotonic() - preparation
                    del fixture
                    phase = "warmup_pairs" if repetition < warmups else "pairs"
                    record[phase].append({"seed": seed, "order": list(order), "runs": values,
                                          "input_stage_seconds": stage_seconds,
                                          "speedup": values["0"]["seconds"] / values["1"]["seconds"]})
                    atomic_json(REPORTS / "details.json", report)
                if measured:
                    pairs = record["pairs"]
                    # Every call has already been reset and fully checked.
                    # The paired statistic is fixed before any timing is seen.
                    summary = summarize_pairs(pairs)
                    record["speedup"] = summary["speedup"]
                    record["timing_summary"] = summary
                    order_medians = summary["order_medians"]
                    record["candidate_seconds"] = summary["latency_seconds"]["1"]
                    record["ratio_min"] = min(pair["speedup"] for pair in pairs)
                    record["ratio_max"] = max(pair["speedup"] for pair in pairs)
                    record["payload_bytes"] = 2 * l * pages * PAGE * d * 2
                    record["order_medians"] = order_medians
                print(f"Checked {case_index + 1}/{len(selected_cases)}: L={l} D={d} pages={pages} {kind}", flush=True)
            if worker:
                worker.close()
                worker = None
            if active_stability is not None:
                run_identity_stability(*active_stability, baseline, baseline_plan,
                                       directory, settings, deadline, report, "after")
            from stability import summarize_controls
            if quick:
                report["stability_summary"] = {"performed": False,
                    "reason": "Focused feedback; full validation is required"}
            else:
                report["stability_summary"] = summarize_controls(report["stability_controls"])
                if not report["stability_summary"]["passed"]:
                    raise MeasurementUnstable("Trusted aggregate identity stability exceeds 0.3%")
        finally:
            if worker:
                worker.close()
            for log in directory.glob("worker-*.log"):
                (REPORTS / log.name).write_bytes(log.read_bytes())
    scored = [case for case in report["cases"] if case["scored"]]
    regressions = [case for case in report["cases"] if case["role"] == "regression"]
    if regressions:
        report["large_transfer_regression"] = {
            "cases": len(regressions),
            "advisory_only": True,
            "correctness_required": True,
            "in_primary_aggregate": False,
            "speedup": math.exp(statistics.mean(math.log(c["speedup"]) for c in regressions)),
            "worst_case_speedup": min(c["speedup"] for c in regressions),
            "slower_cases": [{k: c[k] for k in ("L", "D", "pages", "mapping", "speedup")}
                             for c in regressions if c["speedup"] < 1]}
    speedup = math.exp(statistics.mean(math.log(case["speedup"]) for case in scored))
    result = {"invalid": 0, "speedup": speedup,
              "latency_ms": 1000 * statistics.mean(case["candidate_seconds"] for case in scored),
              "payload_gbps": statistics.mean(case["payload_bytes"] / case["candidate_seconds"] / 1e9 for case in scored)}
    if quick and report.get("timing_representative") is False:
        result.update(timing_representative=False, hardware_warning=report["pcie_link_warning"])
    report.update(status="valid", result=performance_feedback(result))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--submission", type=Path, default=Path("/workspace/submission"))
    args = parser.parse_args(argv)
    REPORTS.mkdir(parents=True, exist_ok=True, mode=0o700)
    REPORTS.chmod(0o700)
    with (REPORTS / ".lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Another validation owns the reports and GPU", file=sys.stderr)
            return 1
        for filename in ("reward.json", "reward.txt", "quick.json", "details.json",
                         "environment_unsupported.json", "measurement_unstable.json"):
            (REPORTS / filename).unlink(missing_ok=True)
        report = {"status": "running"}
        try:
            result = run_evaluation(args.submission, args.quick, report)
        except MeasurementUnstable as exc:
            report.update(status="measurement_unstable", error=str(exc))
            atomic_json(REPORTS / "details.json", report)
            atomic_json(REPORTS / "measurement_unstable.json", {"reason": str(exc)})
            print(report["error"], file=sys.stderr)
            return 1
        except EnvironmentUnsupported as exc:
            # Hardware compatibility is established before measurements begin.
            # A later failure retains diagnostics and produces no result.
            if report.get("cases") or report.get("stability_controls"):
                report.update(status="environment_error", error=str(exc))
                atomic_json(REPORTS / "details.json", report)
                print(report["error"], file=sys.stderr)
                return 1
            report.update(status="environment_unsupported", error=str(exc))
            atomic_json(REPORTS / "details.json", report)
            atomic_json(REPORTS / "environment_unsupported.json", {"reason": str(exc)})
            print(report["error"], file=sys.stderr)
            return 1
        except InvalidSubmission as exc:
            report.update(status="invalid", error=str(exc))
            result = {"invalid": 1, "speedup": 0.0,
                      "latency_ms": 0.0, "payload_gbps": 0.0}
        except Exception as exc:
            report.update(status="environment_error", error=f"{type(exc).__name__}: {exc}")
            atomic_json(REPORTS / "details.json", report)
            print(report["error"], file=sys.stderr)
            return 1
        feedback = performance_feedback(result)
        report["result"] = feedback
        atomic_json(REPORTS / "details.json", report)
        # Quick mode never leaves a reward.json that resembles full validation.
        if not args.quick:
            # Result normalization belongs to installed evaluation infrastructure,
            # outside the workspace's engineering feedback implementation.
            try:
                result = json.loads(subprocess.check_output(
                    [sys.executable, "-I", str(RESULT_WRITER)],
                    input=json.dumps(result, allow_nan=False).encode(), timeout=10))
                if not math.isfinite(result["reward"]) or not 0 <= result["reward"] <= 1:
                    raise ValueError("Invalid result normalization")
            except Exception as exc:
                report.update(status="environment_error", error=f"Result writer failed: {exc}")
                atomic_json(REPORTS / "details.json", report)
                print(report["error"], file=sys.stderr)
                return 1
        atomic_json(REPORTS / ("quick.json" if args.quick else "reward.json"), feedback if args.quick else result)
        print(json.dumps({"mode": "quick" if args.quick else "full", **feedback,
                          "timing_representative": report.get("timing_representative", True),
                          "hardware_warning": report.get("pcie_link_warning")}))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
