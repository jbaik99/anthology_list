"""Author-only H100 smoke checks, invoked only by the generated probe ZIP.

Uses the real compiler, UID-isolated worker, fresh fixtures and CPU oracle.
Does not import CUDA into this supervisor or change the evaluation workload.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import tempfile
import time
import traceback

RUNTIME = Path("/workspace/runtime")
SOLUTION = Path(__file__).resolve().parents[1]
OUTPUT = Path("/logs/agent/hicache-probe")
SUBMISSION = Path("/workspace/submission")
BUDGET_SECONDS = 600


class ProbeFailure(Exception):
    pass


def check_case(worker, fixture, baseline_plan, candidate_plan, *, invalid=False):
    """Every run starts fresh and is inspected before its timing is accepted."""
    runs = []
    for module, plan in ((0, baseline_plan), (1, candidate_plan)):
        worker.prepare(fixture)
        seconds = worker.timed_call(module, plan, len(fixture.src_pages))
        try:
            diagnostics = worker.inspect(fixture)
        except Exception as exc:
            # A compiler error, timeout or crash is not evidence that the
            # stale-answer control was caught by the complete output check.
            from plan import InvalidSubmission
            if (module == 1 and invalid and isinstance(exc, InvalidSubmission)
                    and str(exc).startswith("Destination mismatch:")):
                runs.append({"module": module, "outcome": "rejected_output", "reason": str(exc)})
                return runs
            raise
        if module == 1 and invalid:
            raise ProbeFailure("Incorrect control passed the complete output check")
        runs.append({"module": module, "outcome": "correct",
                     "seconds": seconds, **diagnostics})
    return runs


def command_record(command):
    try:
        result = subprocess.run(command, text=True, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, timeout=10, check=False)
        return {"returncode": result.returncode, "output": result.stdout[-12000:]}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"error": str(exc)}


def machine_info():
    return {
        "uid": os.geteuid(), "platform": list(os.uname()),
        "cpu_affinity": sorted(os.sched_getaffinity(0)),
        "memlock_limit": list(resource.getrlimit(resource.RLIMIT_MEMLOCK)),
        "placement": [line for line in Path("/proc/self/status").read_text().splitlines()
                      if line.startswith(("Cpus_allowed_list:", "Mems_allowed_list:"))],
        "gpu": command_record(["nvidia-smi"]),
        "topology": command_record(["nvidia-smi", "topo", "-m"]),
        "toolchain": command_record(["/usr/local/cuda/bin/nvcc", "--version"]),
    }


def publish(report):
    """Keep essential evidence in stdout and the captured submission summary."""
    OUTPUT.mkdir(parents=True, exist_ok=True, mode=0o700)
    text = json.dumps(report, indent=2, allow_nan=False) + "\n"
    (OUTPUT / "probe-report.json").write_text(text)
    SUBMISSION.mkdir(parents=True, exist_ok=True)
    (SUBMISSION / "summary.md").write_text(
        "## Experiments\n\nAuthor H100 smoke probe only; this is not full validation, "
        "baseline calibration, or evidence for the performance target.\n\n"
        "```json\n" + text + "```\n\n## Submitted solution\n\n"
        "Unmodified direct starter. Probe diagnostics are recorded above.\n")


def run(report):
    sys.path.insert(0, str(RUNTIME))
    import evaluate
    from fixtures import make_fixture
    from plan import read_submission

    if os.geteuid() != 0:
        raise ProbeFailure("The trusted probe supervisor needs root; submitted kernels still run as UID 2000")
    settings = json.loads((RUNTIME / "settings.json").read_text())
    settings["build_timeout_seconds"] = 120
    settings["io_timeout_seconds"] = 60
    deadline = time.monotonic() + BUDGET_SECONDS
    baseline_files, baseline_plan = read_submission(SUBMISSION)
    report["machine"] = machine_info()
    publish(report)

    with tempfile.TemporaryDirectory(prefix="hicache-author-probe-") as temporary:
        directory = Path(temporary)
        directory.chmod(0o711)

        def progress(stage):
            report["stage"] = stage
            publish(report)
            print(f"HICACHE_PROBE_STAGE {stage}", flush=True)
            if time.monotonic() >= deadline:
                raise ProbeFailure("Probe diagnostic budget exhausted")

        def compile_module(files, label):
            progress("compile_" + label)
            settings["build_timeout_seconds"] = min(120, max(1, deadline - time.monotonic()))
            return evaluate.compile_sources(files, directory / label, settings, label)

        def exercise(label, baseline, candidate, candidate_plan, cases, *, invalid=False):
            progress(label)
            for index, (layers, width, pages, mapping) in enumerate(cases):
                progress(f"{label}_{index + 1}")
                record = {"check": label, "layers": layers, "width": width,
                          "pages": pages, "mapping": mapping, "seed": 192000 + index}
                report["checks"].append(record)
                worker = evaluate.Worker(layers, width, baseline, candidate, directory, settings, deadline)
                try:
                    record["device"] = worker.device
                    fixture = make_fixture(layers, width, pages, mapping, record["seed"], 0)
                    record["runs"] = check_case(worker, fixture, baseline_plan, candidate_plan, invalid=invalid)
                    del fixture
                    record["outcome"] = "expected_rejection" if invalid else "correct"
                finally:
                    worker.close()
                publish(report)

        try:
            progress("memory_admission")
            report["memory_admission"] = evaluate.preflight_memory(directory, deadline)
            baseline = compile_module(baseline_files, "baseline")
            # Start with the smallest real runtime geometry. Worker admission
            # checks the H100 and HMM/ATS attributes before any kernel execution.
            exercise("direct", baseline, baseline, baseline_plan,
                     [(16, 256, 0, "contiguous"), (16, 256, 1, "boundary"),
                      (16, 256, 3, "boundary"), (16, 256, 4, "scattered")])
            comparator_files, comparator_plan = read_submission(SOLUTION / "comparator")
            comparator = compile_module(comparator_files, "staged")
            exercise("staged", baseline, comparator, comparator_plan,
                     [(16, 256, 3, "boundary"), (32, 1024, 17, "permuted"),
                      (64, 1024, 16, "scattered")])
            controls = {"kernels.cu": (SOLUTION / "negative_controls/kernels.cu").read_text()}
            negative = compile_module(controls, "negative_controls")
            for entry in ("no_copy", "already_there"):
                plan = {"version": 1, "default": {"form": "direct", "entry": entry,
                        "blocks": 128, "threads": 256}, "rules": []}
                exercise(entry, baseline, negative, plan, [(16, 256, 4, "scattered")], invalid=True)
        finally:
            # Copy before TemporaryDirectory removes compiler and worker logs.
            logs = {}
            for path in sorted(directory.rglob("*.log")):
                name = path.relative_to(directory).as_posix().replace("/", "-")
                content = path.read_text(errors="replace")
                (OUTPUT / name).write_text(content)
                logs[name] = content[-12000:]
            report["logs_tail"] = logs


def main():
    started = time.monotonic()
    report = {"kind": "hicache-author-smoke-probe", "status": "running", "checks": [],
              "scope": "diagnostic subset only; no full-suite metric or target qualification"}
    publish(report)
    try:
        run(report)
        report.update(status="passed", stage="complete")
        code = 0
    except Exception as exc:
        report.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        print(traceback.format_exc(), file=sys.stderr, flush=True)
        code = 1
    finally:
        report["elapsed_seconds"] = time.monotonic() - started
        publish(report)
        print("HICACHE_PROBE_RESULT " + json.dumps(report, allow_nan=False), flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
