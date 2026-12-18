"""Integrated author qualification after the HMM failure; no formal score.

Memory admission -> controls -> identity timing -> simple optimization scout ->
all development geometries/mapping classes. Checkpoints survive any later failure.
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))
from probe import check_case, machine_info
from timing_probe import checked_pair, summarize

SOLUTION = Path(__file__).resolve().parents[1]
RUNTIME = Path("/workspace/runtime")
OUTPUT = Path("/logs/agent/hicache-recovery-probe")
SUBMISSION = Path("/workspace/submission")
BUDGET_SECONDS = 2400
NEGATIVES = ("no_copy", "already_there", "swapped_pages", "flipped_bit", "unselected_write")
TIMING_CASES = ((16, 256, 4, "scattered"), (64, 1024, 64, "scattered"))


class BudgetIncomplete(Exception):
    pass


def scout_plans(direct, staged):
    plans = []
    for blocks in (32, 128, 256):
        plan = copy.deepcopy(direct)
        plan["default"].update(blocks=blocks, threads=256)
        plans.append((f"direct_{blocks}x256", plan))
    for slots in (1, 2):
        plan = copy.deepcopy(staged)
        plan["default"]["slots"] = slots
        plans.append((f"staged_{slots}_slot", plan))
    return plans


def publish(report):
    OUTPUT.mkdir(parents=True, exist_ok=True, mode=0o700)
    text = json.dumps(report, indent=2, allow_nan=False) + "\n"
    temporary = OUTPUT / "recovery-report.tmp"
    temporary.write_text(text)
    temporary.replace(OUTPUT / "recovery-report.json")
    SUBMISSION.mkdir(parents=True, exist_ok=True)
    (SUBMISSION / "summary.md").write_text(
        "## Experiments\n\nAuthor qualification only. No formal score or calibrated target. "
        "The scout compares simple methods at two endpoints; it cannot establish sustained "
        "headroom or replace the full repeated public/protected evaluations.\n\n```json\n" +
        text + "```\n\n## Submitted solution\n\nUnmodified direct starter.\n")


def run(report):
    sys.path.insert(0, str(RUNTIME))
    import evaluate
    from fixtures import cases, make_fixture
    from plan import read_submission

    if os.geteuid() != 0:
        raise RuntimeError("CPU supervisor requires root; all CUDA workers run as UID 2000")
    started = time.monotonic()
    deadline = started + BUDGET_SECONDS
    settings = json.loads((RUNTIME / "settings.json").read_text())
    report["machine_start"] = machine_info()
    recent_costs = []

    def checkpoint(stage, reserve=0):
        report.update(stage=stage, elapsed_seconds=time.monotonic() - started,
                      remaining_seconds=max(0, deadline - time.monotonic()))
        publish(report)
        print(f"HICACHE_RECOVERY_STAGE {stage} remaining={report['remaining_seconds']:.1f}s", flush=True)
        if report["remaining_seconds"] < reserve:
            raise BudgetIncomplete(f"Stopped before {stage}; completed checks are retained")

    def fixture_checked_pair(worker, shape, baseline_plan, candidate_plan, index, seed):
        reserve = max(60, 2 * max(recent_costs[-4:], default=0) + 30)
        checkpoint(report["stage"], reserve)
        pair_start = time.monotonic()
        fixture = make_fixture(*shape, seed, 0)
        fixture_seconds = time.monotonic() - pair_start
        result = checked_pair(worker, fixture, baseline_plan, candidate_plan, index)
        del fixture
        recent_costs.append(time.monotonic() - pair_start)
        result.update(seed=seed, fixture_seconds=fixture_seconds,
                      total_wall_seconds=recent_costs[-1])
        return result

    with tempfile.TemporaryDirectory(prefix="hicache-recovery-") as temporary:
        directory = Path(temporary)
        directory.chmod(0o711)
        try:
            checkpoint("memory_admission")
            report["memory_admission"] = evaluate.preflight_memory(directory, deadline)
            baseline_files, baseline_plan = read_submission(SUBMISSION)
            staged_files, staged_plan = read_submission(SOLUTION / "comparator")
            combined = {"kernels.cu": baseline_files["kernels.cu"] + "\n" + staged_files["kernels.cu"]}
            modules = {}
            for label, files in (("baseline", baseline_files), ("combined", combined),
                                 ("negative", {"kernels.cu": (SOLUTION / "negative_controls/kernels.cu").read_text()})):
                checkpoint("compile_" + label, 120)
                modules[label] = evaluate.compile_sources(files, directory / label, settings, label)

            for name in NEGATIVES:
                checkpoint("negative_" + name, 60)
                plan = {"version": 1, "default": {"form": "direct", "entry": name,
                        "blocks": 128, "threads": 256}, "rules": []}
                worker = evaluate.Worker(16, 256, modules["baseline"], modules["negative"], directory, settings, deadline)
                try:
                    fixture = make_fixture(16, 256, 4, "scattered", 192400, 0)
                    runs = check_case(worker, fixture, baseline_plan, plan, invalid=True)
                    del fixture
                    report["controls"].append({"name": name, "runs": runs})
                finally:
                    worker.close()
                publish(report)

            # Identity uses the exact same cubin on both sides, on this host and
            # this guard revision. Old-host noise estimates are not carried over.
            for label in ("identity", "scout"):
                for shape_index, shape in enumerate(TIMING_CASES):
                    selected = [("identity", baseline_plan)] if label == "identity" else scout_plans(baseline_plan, staged_plan)
                    candidate = modules["baseline"] if label == "identity" else modules["combined"]
                    checkpoint(f"{label}_L{shape[0]}_D{shape[1]}", 120)
                    worker = evaluate.Worker(shape[0], shape[1], modules["baseline"], candidate, directory, settings, deadline)
                    try:
                        for name, plan in selected:
                            record = {"name": name, "shape": list(shape), "warmups": [], "pairs": [], "device": worker.device}
                            report["experiments"].append(record)
                            # Two warm-ups and four measured pairs, balanced in
                            # order. Every warm-up and measurement gets full checks.
                            for phase, count in (("warmups", 2), ("pairs", 4)):
                                for index in range(count):
                                    checkpoint(f"{label}_{shape_index}_{name}_{phase}_{index + 1}")
                                    seed = 192500 + shape_index * 100 + index + (10 if phase == "warmups" else 0)
                                    record[phase].append(fixture_checked_pair(worker, shape, baseline_plan, plan, index, seed))
                                    publish(report)
                            record["summary"] = summarize(record["pairs"])
                            publish(report)
                    finally:
                        worker.close()

            # One checked pair per development case is a coverage check, not a
            # repeated performance measurement or protected-verifier execution.
            for index, (layers, width, pages, mapping, measured) in enumerate(cases(False)):
                checkpoint(f"matrix_{index + 1}_L{layers}_D{width}_P{pages}_{mapping}", 120)
                worker = evaluate.Worker(layers, width, modules["baseline"], modules["combined"], directory, settings, deadline)
                try:
                    record = {"shape": [layers, width, pages, mapping], "measured_case": measured}
                    report["coverage"].append(record)
                    record["pair"] = fixture_checked_pair(worker, record["shape"], baseline_plan, staged_plan, index, 193000 + index)
                finally:
                    worker.close()
                publish(report)
        finally:
            for log in directory.rglob("*.log"):
                name = log.relative_to(directory).as_posix().replace("/", "-")
                content = log.read_text(errors="replace")
                (OUTPUT / name).write_text(content)
                report["logs_tail"][name] = content[-16000:]
            report["machine_end"] = machine_info()


def main():
    report = {"kind": "hicache-recovery", "status": "running", "controls": [],
              "experiments": [], "coverage": [], "logs_tail": {}, "budget_seconds": BUDGET_SECONDS,
              "scope": "memory admission, five negative controls, paired endpoint scout, development coverage; no formal score"}
    started = time.monotonic()
    publish(report)
    try:
        run(report)
        report.update(status="completed", stage="complete")
        code = 0
    except BudgetIncomplete as exc:
        report.update(status="incomplete_budget", error=str(exc))
        code = 4
    except Exception as exc:
        report.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        print(traceback.format_exc(), file=sys.stderr, flush=True)
        code = 1
    report["elapsed_seconds"] = time.monotonic() - started
    publish(report)
    print("HICACHE_RECOVERY_RESULT " + json.dumps(report, allow_nan=False), flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
