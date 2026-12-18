"""Author diagnostic: unchanged-kernel controls before interpreting speedups.

The ordinary evaluator and its score are not changed by this experiment.
Every warm-up and measured output is checked after a fresh preparation.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import statistics
import sys
import tempfile
import time
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))
from probe import machine_info, command_record

RUNTIME = Path("/workspace/runtime")
SOLUTION = Path(__file__).resolve().parents[1]
OUTPUT = Path("/logs/agent/hicache-timing-probe")
SUBMISSION = Path("/workspace/submission")
BUDGET_SECONDS = 720
CASES = ((16, 256, 4, "scattered"), (64, 1024, 64, "scattered"))
PROFILES = (("identity_current_protocol", 0, 5),
            ("identity_warmed", 2, 6), ("staged_warmed", 2, 6))


def select_workload(case_name, profile_name):
    indices = {"all": (0, 1), "small": (0,), "large": (1,)}[case_name]
    profiles = tuple(profile for profile in PROFILES
                     if profile_name == "all" or profile[0] == profile_name)
    if not profiles:
        raise ValueError("Unknown diagnostic profile")
    return indices, profiles


def checked_pair(worker, fixture, baseline_plan, candidate_plan, pair_index):
    """Alternate ordering; each side gets its own reset and full inspection."""
    order = (0, 1) if pair_index % 2 == 0 else (1, 0)
    runs = {}
    pair_start = time.monotonic()
    for module in order:
        prepare_start = time.monotonic()
        worker.prepare(fixture)
        prepare_seconds = time.monotonic() - prepare_start
        seconds = worker.timed_call(module, candidate_plan if module else baseline_plan,
                                    len(fixture.src_pages))
        inspect_start = time.monotonic()
        diagnostics = worker.inspect(fixture)
        inspect_seconds = time.monotonic() - inspect_start
        if not math.isfinite(seconds) or seconds <= 0:
            raise RuntimeError("Non-finite or non-positive timing")
        runs[str(module)] = {"seconds": seconds, "prepare_seconds": prepare_seconds,
                             "inspect_seconds": inspect_seconds, **diagnostics}
    return {"order": list(order), "runs": runs,
            "ratio": runs["0"]["seconds"] / runs["1"]["seconds"],
            "wall_seconds": time.monotonic() - pair_start}


def summarize(pairs):
    return {
        "paired_ratio_median": statistics.median(pair["ratio"] for pair in pairs),
        "ratio_min": min(pair["ratio"] for pair in pairs),
        "ratio_max": max(pair["ratio"] for pair in pairs),
        "baseline_median_ms": 1000 * statistics.median(pair["runs"]["0"]["seconds"] for pair in pairs),
        "candidate_median_ms": 1000 * statistics.median(pair["runs"]["1"]["seconds"] for pair in pairs),
        "baseline_first_ratio_median": statistics.median(pair["ratio"] for pair in pairs if pair["order"][0] == 0),
        "candidate_first_ratio_median": statistics.median(pair["ratio"] for pair in pairs if pair["order"][0] == 1),
    }


def publish(report):
    OUTPUT.mkdir(parents=True, exist_ok=True, mode=0o700)
    text = json.dumps(report, indent=2, allow_nan=False) + "\n"
    (OUTPUT / "timing-report.json").write_text(text)
    SUBMISSION.mkdir(parents=True, exist_ok=True)
    (SUBMISSION / "summary.md").write_text(
        "## Experiments\n\nAuthor timing diagnostic on selected geometries only. "
        "Warm-ups are checked but excluded from measured summaries. "
        "This does not establish the full-suite target or remaining optimization headroom.\n\n"
        "```json\n" + text + "```\n\n## Submitted solution\n\n"
        "Unmodified direct starter. The staged comparator is tested only inside the author probe.\n")


def run(report, case_indices, profiles):
    sys.path.insert(0, str(RUNTIME))
    import evaluate
    from fixtures import make_fixture
    from plan import read_submission

    if os.geteuid() != 0:
        raise RuntimeError("Trusted supervisor requires root; worker and compiler must run as UID 2000")
    diagnostic_start = time.monotonic()
    deadline = diagnostic_start + BUDGET_SECONDS
    settings = json.loads((RUNTIME / "settings.json").read_text())
    settings["io_timeout_seconds"] = 60
    report["machine_start"] = machine_info()
    baseline_files, baseline_plan = read_submission(SUBMISSION)
    comparator_files, comparator_plan = read_submission(SOLUTION / "comparator")

    def progress(stage):
        report["stage"] = stage
        report["diagnostic_elapsed_seconds"] = time.monotonic() - diagnostic_start
        report["budget_remaining_seconds"] = max(0, deadline - time.monotonic())
        publish(report)
        print(f"HICACHE_TIMING_STAGE {stage} elapsed={report['diagnostic_elapsed_seconds']:.3f}s "
              f"remaining={report['budget_remaining_seconds']:.3f}s", flush=True)
        if time.monotonic() >= deadline:
            raise RuntimeError("Timing probe diagnostic budget exhausted; retain partial evidence")

    with tempfile.TemporaryDirectory(prefix="hicache-timing-") as temporary:
        directory = Path(temporary)
        directory.chmod(0o711)
        try:
            progress("memory_admission")
            report["memory_admission"] = evaluate.preflight_memory(directory, deadline)
            modules = {}
            for label, files in (("baseline", baseline_files), ("staged", comparator_files)):
                progress("compile_" + label)
                settings["build_timeout_seconds"] = min(120, max(1, deadline - time.monotonic()))
                modules[label] = evaluate.compile_sources(files, directory / label, settings, label)
            for case_index in case_indices:
                layers, width, pages, mapping = CASES[case_index]
                for profile, warmups, repetitions in profiles:
                    progress(f"L{layers}_D{width}_P{pages}_{profile}")
                    candidate = modules["staged"] if profile == "staged_warmed" else modules["baseline"]
                    plan = comparator_plan if profile == "staged_warmed" else baseline_plan
                    record = {"profile": profile, "layers": layers, "width": width,
                              "pages": pages, "mapping": mapping, "warmup_pairs": [], "measured_pairs": []}
                    report["experiments"].append(record)
                    worker_start = time.monotonic()
                    worker = evaluate.Worker(layers, width, modules["baseline"], candidate,
                                             directory, settings, deadline)
                    try:
                        record["worker_setup_seconds"] = time.monotonic() - worker_start
                        record["device"] = worker.device
                        for phase, count in (("warmup_pairs", warmups), ("measured_pairs", repetitions)):
                            for pair_index in range(count):
                                progress(f"L{layers}_{profile}_{phase}_{pair_index + 1}")
                                # Identical input sequences across profiles, but
                                # fresh source/destination contents for each pair.
                                seed = 192100 + case_index * 1000 + pair_index + (100 if phase == "warmup_pairs" else 0)
                                fixture_start = time.monotonic()
                                fixture = make_fixture(layers, width, pages, mapping, seed, 0)
                                fixture_seconds = time.monotonic() - fixture_start
                                pair = checked_pair(worker, fixture, baseline_plan, plan, pair_index)
                                del fixture
                                pair["seed"] = seed
                                pair["fixture_seconds"] = fixture_seconds
                                record[phase].append(pair)
                                publish(report)
                        record["summary"] = summarize(record["measured_pairs"])
                        print("HICACHE_TIMING_SUMMARY " + json.dumps(
                            {"profile": profile, "layers": layers, "width": width,
                             "pages": pages, **record["summary"]}), flush=True)
                    finally:
                        worker.close()
                    publish(report)
        finally:
            report["logs_tail"] = {}
            for path in sorted(directory.rglob("*.log")):
                name = path.relative_to(directory).as_posix().replace("/", "-")
                content = path.read_text(errors="replace")
                (OUTPUT / name).write_text(content)
                report["logs_tail"][name] = content[-12000:]
            report["gpu_end"] = command_record(["nvidia-smi"])


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", choices=("all", "small", "large"), default="all")
    parser.add_argument("--profile", choices=("all",) + tuple(p[0] for p in PROFILES), default="all")
    args = parser.parse_args(argv)
    case_indices, profiles = select_workload(args.case, args.profile)
    started = time.monotonic()
    report = {"kind": "hicache-timing-diagnostic", "status": "running", "experiments": [],
              "scope": "selected diagnostic cases; no formal score, no target or headroom qualification",
              "selection": {"case": args.case, "profile": args.profile},
              "planned_calls": len(case_indices) * sum(2 * (warmups + pairs) for _, warmups, pairs in profiles),
              "profiles": [{"name": name, "warmup_pairs": warmups, "measured_pairs": pairs}
                           for name, warmups, pairs in profiles]}
    publish(report)
    try:
        run(report, case_indices, profiles)
        report.update(status="completed", stage="complete")
        code = 0
    except Exception as exc:
        report.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        print(traceback.format_exc(), file=sys.stderr, flush=True)
        code = 1
    finally:
        report["elapsed_seconds"] = time.monotonic() - started
        publish(report)
        print("HICACHE_TIMING_RESULT " + json.dumps(report, allow_nan=False), flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
