"""Bounded author comparison, not a full-suite qualification or baseline result.

Three fixed scattered workloads compare the previous kernels and request-order staging against
the previously selected global baseline. All calls get fresh data and a complete
oracle. No remote dispatch or starter mutation happens here.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import sys
import tempfile
import time
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qualify as q

CASES = ((16, 256, 4, "scattered"), (32, 1024, 16, "scattered"), (64, 1024, 64, "scattered"))
ENTRIES = ("direct_subwarp8", "direct_subwarp16", "direct_striped8", "direct_striped16")
BASELINE = q.direct(32, 128)
SOURCE_FILES = ("kernels.cu", "direct_vector.cuh", "warp_vector.cuh", "subwarp.cuh")
WARMUPS, PAIRS, IDENTITY_WARMUPS, IDENTITY_PAIRS = 1, 4, 2, 6


class UnstableTiming(RuntimeError):
    pass


def plans():
    previous = json.loads((q.SOLUTION / "qualification/research-existing-plan.json").read_text())
    result = {"previous_best": previous}
    result.update({entry: q.direct(128, 128, entry) for entry in ENTRIES})
    for slots in (1, 2):
        plan = q.direct(32, 128)
        for l, d, p, _ in CASES:
            chunk = min(p, (256 << 20) // (2 * slots * 64 * l * d * 2))
            plan["rules"].append({"when": {"L": l, "D": d, "pages": p},
                "execute": {"form": "staged", "entry": "gather_warp", "blocks": 128,
                    "threads": 256, "chunk_pages": chunk, "slots": slots}})
        result[f"staged_{slots}"] = plan
    for plan in result.values():
        q.validate_plan(plan)
        for shape in CASES:
            q.select(plan, *shape[:3])
    return result


def identity_summary(pairs):
    by_order = [statistics.median(p["ratio"] for p in pairs if p["order"][0] == side)
                for side in (0, 1)]
    median = statistics.median(p["ratio"] for p in pairs)
    # Author triage thresholds, not reward rules or confidence intervals.
    stable = abs(median - 1) <= 0.03 and max(abs(x - 1) for x in by_order) <= 0.05
    return {"median": median, "baseline_first_median": by_order[0],
            "candidate_first_median": by_order[1], "stable": stable}


def summary(rows):
    result = {}
    for name in plans():
        ratios = [statistics.median(row["measurements"][name]["ratios"]) for row in rows]
        result[name] = {"diagnostic_three_case_speedup": q.geometric(ratios), "per_case_speedup": ratios}
    return result


def run(args, report, publish):
    if q.os.geteuid() != 0:
        raise RuntimeError("Run inside the hosted task image as root")
    started = time.monotonic()
    deadline = started + args.budget_seconds
    settings = json.loads((q.RUNTIME / "settings.json").read_text())
    settings["timing_mode"] = "armed"
    report.update(plans=plans(), baseline=BASELINE, hardware=q.evaluate.hardware_info(),
                  toolchain=q.evaluate.toolchain_info(), host_access=q.host_receipt.collect(q.evaluate))
    baseline_files, _ = q.read_submission(q.RUNTIME.parent / "starter")
    combined = {"kernels.cu": baseline_files["kernels.cu"] + "\n" + "\n".join(
        (q.SOLUTION / "comparator" / name).read_text() for name in SOURCE_FILES)}
    report["source_sha256"] = hashlib.sha256(combined["kernels.cu"].encode()).hexdigest()
    report["runtime_sha256"] = hashlib.sha256(b"".join(
        p.relative_to(q.RUNTIME).as_posix().encode() + b"\0" + p.read_bytes()
        for p in sorted(q.RUNTIME.rglob("*")) if p.is_file() and "__pycache__" not in p.parts)).hexdigest()
    pair_cost = 1.0

    def checkpoint(stage, next_cost=0):
        changed = report.get("stage") != stage
        report.update(stage=stage, elapsed_seconds=time.monotonic() - started)
        publish()
        if changed:
            print(f"RESEARCH_STAGE {stage} elapsed={report['elapsed_seconds']:.1f}s "
                  f"remaining={max(0, deadline - time.monotonic()):.1f}s", flush=True)
        if deadline - time.monotonic() < max(90, 1.5 * next_cost):
            raise q.BudgetIncomplete("Insufficient budget for another fully checked operation; partial evidence saved")

    def checked(worker, fixture, plan, index, identity=False):
        nonlocal pair_cost
        checkpoint(report["stage"], pair_cost)
        begin = time.monotonic()
        result = q.checked_pair(worker, fixture, BASELINE, plan, index, identity)
        pair_cost = max(pair_cost, time.monotonic() - begin)
        report["completed_pairs"] += 1
        return result

    with tempfile.TemporaryDirectory(prefix="hicache-research-") as temporary:
        directory = Path(temporary)
        directory.chmod(0o711)
        try:
            checkpoint("memory-admission")
            report["memory_admission"] = q.evaluate.preflight_memory(directory, deadline)
            modules = {}
            for name, files in (("baseline", baseline_files), ("combined", combined),
                ("negative", {"kernels.cu": (q.SOLUTION / "negative_controls/kernels.cu").read_text()})):
                checkpoint("compile-" + name, settings["build_timeout_seconds"])
                modules[name] = q.evaluate.compile_sources(files, directory / name, settings, name)
            with q.context_worker(16, 256, modules["baseline"], modules["negative"],
                                  directory, settings, deadline) as worker:
                for name in q.NEGATIVES:
                    checkpoint("negative-" + name, pair_cost)
                    fixture = q.make_fixture(16, 256, 4, "scattered", 192800, 0)
                    try:
                        checked(worker, fixture, q.direct(128, 128, name), 0)
                    except q.evaluate.InvalidSubmission as exc:
                        if "Destination mismatch" not in str(exc):
                            raise
                        report["controls"].append({"name": name, "rejected": str(exc)})
                    else:
                        raise RuntimeError("Negative control accepted: " + name)
                del fixture

            for case_index, (l, d, p, mode) in enumerate(CASES):
                checkpoint(f"case-{l}-{d}-{p}", pair_cost)
                row = {"shape": [l, d, p, mode], "identity": [], "identity_warmups": [],
                       "measurements": {name: {"ratios": [], "pairs": [], "warmups": []} for name in report["plans"]}}
                report["cases"].append(row)
                with q.context_worker(l, d, modules["baseline"], modules["combined"],
                                      directory, settings, deadline) as worker:
                    # This is actual module-0 versus module-0, not two modules
                    # compiled from superficially similar source.
                    for index in range(IDENTITY_WARMUPS + IDENTITY_PAIRS):
                        checkpoint(f"identity/{l}-{d}-{p}/{index}", pair_cost)
                        fixture = q.make_fixture(l, d, p, mode, 192810 + case_index * 100 + index, 0)
                        result = checked(worker, fixture, BASELINE, index, identity=True)
                        row["identity_warmups" if index < IDENTITY_WARMUPS else "identity"].append(result)
                        del fixture
                    row["identity_summary"] = identity_summary(row["identity"])
                    row["diagnostics"] = worker.diagnostics()
                    publish()
                    if not row["identity_summary"]["stable"]:
                        raise UnstableTiming(f"Identity/order check failed for {l}/{d}/{p}; candidate sweep stopped")

                    for index in range(WARMUPS + PAIRS):
                        fixture = q.make_fixture(l, d, p, mode, 193100 + case_index * 100 + index, 0)
                        names = list(report["plans"])
                        if index % 2:
                            names.reverse()
                        for name in names:
                            checkpoint(f"{l}-{d}-{p}/{name}/{index}", pair_cost)
                            result = checked(worker, fixture, report["plans"][name], index)
                            target = row["measurements"][name]
                            target["warmups" if index < WARMUPS else "pairs"].append(result)
                            if index >= WARMUPS:
                                target["ratios"].append(result["ratio"])
                            publish()
                        del fixture
                    print("RESEARCH_CASE " + json.dumps({"shape": row["shape"], "speedups": {
                        name: statistics.median(value["ratios"]) for name, value in row["measurements"].items()}}), flush=True)
            report["comparison"] = summary(report["cases"])
            # GPU edge validation uses every new direct entry on generic, empty,
            # single-page and unordered-boundary inputs. All bytes are inspected.
            with q.context_worker(7, 768, modules["baseline"], modules["combined"],
                                  directory, settings, deadline) as worker:
                for name in ENTRIES:
                    for pages, mode in ((0, "contiguous"), (1, "boundary"), (3, "boundary")):
                        checkpoint(f"edge/{name}/{pages}", pair_cost)
                        fixture = q.make_fixture(7, 768, pages, mode, 193900 + pages, 0)
                        checked(worker, fixture, q.direct(3, 128, name), pages)
                        report["edges"].append({"entry": name, "pages": pages, "correct": True})
                        del fixture
        finally:
            report["logs_tail"] = {p.relative_to(directory).as_posix(): p.read_text(errors="replace")[-16000:]
                                   for p in directory.rglob("*.log")}
            report["elapsed_seconds"] = time.monotonic() - started


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--budget-seconds", type=int, default=1800)
    parser.add_argument("--output", type=Path, default=Path("/logs/agent/hicache-research"))
    args = parser.parse_args(argv)
    if not 300 <= args.budget_seconds <= 1800:
        parser.error("Author screen budget must be between 300 and 1800 seconds")
    args.output.mkdir(parents=True, exist_ok=True)
    if (args.output / "research-report.json").exists():
        parser.error("Refusing to replace an existing research report")
    report = {"status": "running", "scope": "three-case author diagnostic; NOT full-suite target/headroom qualification",
              "budget_seconds": args.budget_seconds, "completed_pairs": 0,
              "controls": [], "cases": [], "edges": [], "plans": plans()}

    def publish():
        q.evaluate.atomic_json(args.output / "research-report.json", report)

    try:
        run(args, report, publish)
        report.update(status="completed_screen", full_suite_qualified=False)
        code = 0
    except UnstableTiming as exc:
        report.update(status="timing_unstable", error=str(exc))
        code = 5
    except q.BudgetIncomplete as exc:
        report.update(status="incomplete_budget", error=str(exc))
        code = 4
    except q.evaluate.EnvironmentUnsupported as exc:
        report.update(status="environment_unsupported", error=str(exc))
        code = 78
    except Exception as exc:
        report.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        traceback.print_exc()
        code = 1
    finally:
        publish()
        q.SUBMISSION.mkdir(parents=True, exist_ok=True)
        (q.SUBMISSION / "summary.md").write_text("## Experiments\n\n```json\n" +
            json.dumps(report, indent=2) + "\n```\n\n## Submitted solution\n\nUnchanged starter; author diagnostic only.\n")
        print("RESEARCH_RESULT " + json.dumps({k: report[k] for k in ("status", "completed_pairs", "scope")}), flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
