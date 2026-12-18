"""One bounded author batch: controls, launch survey, independent confirmation.

Uses the production worker, external clock, fresh destinations and full oracle.
Does not change the starter or request any remote jobs. Run on two hosted nodes;
pass the first node's chosen-baseline.json to the second with --baseline-plan.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import sys
import tempfile
import time
import traceback

SOLUTION = Path(__file__).resolve().parents[1]
RUNTIME = Path("/workspace/runtime")
SUBMISSION = Path("/workspace/submission")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import host_receipt
sys.path.insert(0, str(RUNTIME if RUNTIME.exists() else SOLUTION.parent / "environment/workspace/runtime"))
import evaluate
from fixtures import make_fixture
from legacy_scope import GEOMETRIES, cases
from plan import read_submission, select, validate_plan

NEGATIVES = ("no_copy", "already_there", "swapped_pages", "flipped_bit", "unselected_write")


class BudgetIncomplete(RuntimeError):
    pass


def geometric(values):
    return math.exp(statistics.mean(math.log(value) for value in values))


def direct(blocks, threads, entry="writeback"):
    return {"version": 1, "default": {"form": "direct", "entry": entry,
            "blocks": blocks, "threads": threads}, "rules": []}


def profiles():
    plans = {f"direct-{b}-{t}": direct(b, t)
             for b in (2, 32, 128, 256) for t in (128, 256, 512, 1024)}
    for slots in (1, 2):
        for budget in (32 << 20, 256 << 20):
            plan = direct(128, 256)
            for l, d, p in GEOMETRIES:
                chunk = max(1, min(p, budget // (2 * slots * 64 * l * d * 2)))
                plan["rules"].append({"when": {"L": l, "D": d, "pages": p},
                    "execute": {"form": "staged", "entry": "gather", "blocks": 128,
                                "threads": 256, "slots": slots, "chunk_pages": chunk}})
            plans[f"staged-{slots}-{budget >> 20}"] = plan
    for blocks in (128, 256):
        plans[f"vector-{blocks}-256"] = direct(blocks, 256, "direct_vector")
        for policy in ("cg", "wt"):
            plans[f"warp-{policy}-{blocks}-256"] = direct(blocks, 256, "direct_warp_" + policy)
    for name, plan in list(plans.items()):
        if name.startswith("staged-"):
            optimized = copy.deepcopy(plan)
            for rule in optimized["rules"]:
                rule["execute"]["entry"] = "gather_warp"
            plans["warp-" + name] = optimized
    for plan in plans.values():
        validate_plan(plan)
        for l, d, p in GEOMETRIES:
            select(plan, l, d, p)
    return plans


def case_key(shape):
    return "/".join(map(str, shape[:4]))


def execution_groups(plans, shape, separate=()):
    """Coalesce exactly identical commands for this geometry, never timings."""
    grouped = {}
    for name, plan in plans.items():
        signature = (name if name in separate else "", json.dumps(select(plan, *shape[:3]), sort_keys=True))
        grouped.setdefault(signature, []).append(name)
    return list(grouped.values())


def kernel_edge_plans(plans):
    """Exercise each entrypoint even when geometry-specific plans fall back."""
    result = {}
    for plan in plans.values():
        for execution in [plan["default"], *(rule["execute"] for rule in plan["rules"])]:
            entry, form = execution["entry"], execution["form"]
            slots = execution.get("slots", 1)
            key = f"{form}-{entry}-{slots}"
            choice = {"form": form, "entry": entry, "blocks": 128, "threads": 256}
            if form == "staged":
                choice.update(slots=slots, chunk_pages=2)
            result[key] = {"version": 1, "default": choice, "rules": []}
    return result


def select_plans(records, plans, fixed_baseline=None):
    expected = {case_key(shape) for shape in cases() if shape[4]}
    if set(records) != expected:
        raise ValueError("The survey must cover all 24 performance cases")
    ratios = {name: geometric(statistics.median(row[name]["ratios"]) for row in records.values())
              for name in plans}
    names = [name for name in plans if name.startswith("direct-")]
    winner = max(names, key=lambda name: (ratios[name], name))
    baseline = copy.deepcopy(fixed_baseline if fixed_baseline is not None else plans[winner])
    validate_plan(baseline)
    if baseline["rules"] or baseline["default"]["form"] != "direct" or baseline["default"]["entry"] != "writeback":
        raise ValueError("A fixed baseline must be one global upstream direct-kernel launch")
    result = {"identity": baseline, "upstream": direct(2, 1024)}
    families = {
        "launch_only": names,
        "staged_one_slot": [n for n in plans if n.startswith("staged-1-")],
        "staged_two_slot": [n for n in plans if n.startswith("staged-2-")],
        # Flat vectorization is an obvious improvement. It belongs in the
        # strong simple comparator, not in the evidence for further headroom.
        "simple_combo": [n for n in plans if not n.startswith("warp-")],
        "optimized_combo": list(plans),
    }
    for label, eligible in families.items():
        plan = copy.deepcopy(baseline)
        for l, d, p in GEOMETRIES:
            # Geometry only: aggregate all mapping modes, never select by input
            # mapping, fixture content, confirmation timing or host identity.
            keys = [case_key((l, d, p, mode)) for mode in ("contiguous", "permuted", "scattered")]
            selected = max(eligible, key=lambda name: geometric(
                statistics.median(records[key][name]["ratios"]) for key in keys))
            plan["rules"].append({"when": {"L": l, "D": d, "pages": p},
                                  "execute": copy.deepcopy(select(plans[selected], l, d, p))})
        validate_plan(plan)
        result[label] = plan
    return baseline, result, ratios


def checked_pair(worker, fixture, baseline, candidate, index, identity=False):
    results = {}
    for module in ((0, 1) if index % 2 == 0 else (1, 0)):
        before = time.monotonic()
        worker.prepare(fixture)
        preparation = time.monotonic() - before
        try:
            # Identity is the same code loaded in BOTH slots, as in official
            # evaluation. Reusing slot zero would conceal module-slot bias.
            actual_module = module
            seconds = worker.timed_call(actual_module, candidate if module else baseline, len(fixture.src_pages))
            checking = time.monotonic()
            diagnostic = worker.inspect(fixture)
        except evaluate.InvalidSubmission as exc:
            if actual_module == 0:
                raise evaluate.EnvironmentFailure(f"Trusted baseline failed: {exc}") from exc
            raise
        results[str(module)] = {"seconds": seconds, "module": actual_module, "prepare_seconds": preparation,
            "inspect_seconds": time.monotonic() - checking, **diagnostic,
            **getattr(worker, "last_inspect_cost", {})}
    return {"runs": results, "ratio": results["0"]["seconds"] / results["1"]["seconds"],
            "order": [0, 1] if index % 2 == 0 else [1, 0]}


def summarize_confirmation(records, names):
    return {name: {"speedup": geometric(statistics.median(row[name]["ratios"]) for row in records.values()),
                   "per_case": {key: statistics.median(row[name]["ratios"]) for key, row in records.items()}}
            for name in names}


def run(args, report, publish):
    if os.geteuid() != 0:
        raise RuntimeError("Run the author batch inside the hosted task image as root")
    start = time.monotonic()
    deadline = start + args.budget_seconds
    settings = json.loads((RUNTIME / "settings.json").read_text())
    settings.update(json.loads((SOLUTION / "qualification/target.json").read_text()))
    report["target_speedup"] = settings["target_speedup"]
    report["toolchain"] = evaluate.toolchain_info()
    report["runtime_sha256"] = hashlib.sha256(b"".join(
        p.relative_to(RUNTIME).as_posix().encode() + b"\0" + p.read_bytes()
        for p in sorted(RUNTIME.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts and p.name != "suite.json")).hexdigest()
    report["node"] = {"cpu": Path("/proc/cpuinfo").read_text(),
                      "memory": Path("/proc/meminfo").read_text(),
                      "affinity": sorted(os.sched_getaffinity(0))}
    nodes = Path("/sys/devices/system/node/online")
    report["node"]["numa_nodes"] = nodes.read_text().strip() if nodes.exists() else "unavailable"
    report["hardware"] = evaluate.hardware_info()
    report["host_access"] = host_receipt.collect(evaluate)

    def checkpoint(stage):
        report.update(stage=stage, elapsed_seconds=time.monotonic() - start)
        publish()
        print(f"QUALIFY {stage} elapsed={report['elapsed_seconds']:.1f}s", flush=True)
        if time.monotonic() > deadline - 60:
            raise BudgetIncomplete("Insufficient remaining time; completed evidence was retained")

    baseline_files, upstream = read_submission(RUNTIME.parent / "starter")
    combined = {"kernels.cu": baseline_files["kernels.cu"] + "\n" +
                (SOLUTION / "comparator/kernels.cu").read_text() + "\n" +
                (SOLUTION / "comparator/direct_vector.cuh").read_text() + "\n" +
                (SOLUTION / "comparator/warp_vector.cuh").read_text() + "\n" +
                (SOLUTION / "comparator/subwarp.cuh").read_text() + "\n" +
                (SOLUTION / "comparator/gather_tiles.cuh").read_text()}
    report["combined_source_sha256"] = hashlib.sha256(combined["kernels.cu"].encode()).hexdigest()
    all_plans = profiles()
    report["survey_plans"] = all_plans
    with tempfile.TemporaryDirectory(prefix="hicache-qualification-") as temporary:
        directory = Path(temporary)
        directory.chmod(0o711)
        try:
            checkpoint("memory-admission")
            report["memory_admission"] = evaluate.preflight_memory(directory, deadline)
            modules = {}
            for name, files in (("baseline", baseline_files), ("combined", combined),
                                ("negative", {"kernels.cu": (SOLUTION / "negative_controls/kernels.cu").read_text()})):
                checkpoint("compile-" + name)
                modules[name] = evaluate.compile_sources(files, directory / name, settings, name)
            for name in NEGATIVES:
                checkpoint("control-" + name)
                with context_worker(16, 256, modules["baseline"], modules["negative"], directory, settings, deadline) as worker:
                    fixture = make_fixture(16, 256, 4, "scattered", 192400, 0)
                    try:
                        checked_pair(worker, fixture, upstream, direct(128, 256, name), 0)
                    except evaluate.InvalidSubmission as exc:
                        if "Destination mismatch" not in str(exc):
                            raise
                        report["controls"].append({"name": name, "rejected": str(exc)})
                    else:
                        raise RuntimeError(f"Negative control incorrectly accepted: {name}")

            def matrix(label, baseline, plans, pairs, warmups):
                output = report[label] = {}
                last = None
                worker = None
                try:
                    for number, shape in enumerate(cases()):
                        l, d, p, kind, measured = shape
                        if not measured:
                            continue
                        checkpoint(label + "/" + case_key(shape))
                        if last != (l, d):
                            if worker:
                                worker.close()
                            worker = evaluate.Worker(l, d, modules["baseline"],
                                modules["combined"], directory, settings, deadline)
                            last = (l, d)
                        key = case_key(shape)
                        output[key] = {name: {"ratios": [], "pairs": []} for name in plans}
                        groups = execution_groups(plans, shape, separate=("identity",))
                        for names in groups:
                            for alias in names[1:]:
                                output[key][alias]["same_execution_as"] = names[0]
                        # Seeds used for confirmation are disjoint from survey.
                        for repetition in range(warmups + pairs):
                            seed = args.seed + (1_000_000 if label.startswith("confirmation") else 0) + number * 100 + repetition
                            fixture = make_fixture(l, d, p, kind, seed, 0)
                            for index, names in enumerate(groups):
                                name = names[0]
                                plan = plans[name]
                                checkpoint(f"{label}/{key}/{repetition}/{name}")
                                # Identical writeback code must execute through
                                # both module slots; module-zero reuse hides
                                # the slot asymmetry under investigation.
                                pair = checked_pair(worker, fixture, baseline, plan, index + repetition,
                                                    identity=(label == "confirmation" and name == "identity"))
                                if repetition >= warmups:
                                    pair["seed"] = seed
                                    for alias in names:
                                        output[key][alias]["pairs"].append(pair)
                                        output[key][alias]["ratios"].append(pair["ratio"])
                            del fixture
                        report.setdefault("placement", {})[key] = worker.diagnostics()
                        if kind == "scattered" and (label == "survey" or
                                (label == "confirmation" and args.fixed_confirmations is not None)):
                            report.setdefault("contiguous_copy", {})[key] = worker.link_reference(p)
                        publish()
                finally:
                    if worker:
                        worker.close()
                return output

            if args.fixed_confirmations is None:
                survey = matrix("survey", upstream, all_plans, args.screen_pairs, 0)
                baseline, confirmations, ranking = select_plans(survey, all_plans, args.fixed_plan)
            else:
                # A second host confirms the first host's frozen choices. A new
                # survey would spend GPU time without changing any accepted plan.
                baseline = args.fixed_plan
                confirmations = args.fixed_confirmations
                ranking = None
                report["survey_reused_from_frozen_plans"] = True
            report.update(chosen_baseline=baseline, survey_geomeans=ranking, confirmation_plans=confirmations)
            evaluate.atomic_json(args.output / "chosen-baseline.json", baseline)
            evaluate.atomic_json(args.output / "confirmation-plans.json", confirmations)
            # Export realizable plans before confirmation, never select on its results.
            for name, plan in confirmations.items():
                evaluate.atomic_json(args.output / (name + "-plan.json"), plan)
            (args.output / "combined-kernels.cu").write_text(combined["kernels.cu"])
            confirmation = matrix("confirmation", baseline, confirmations, args.confirm_pairs, 2)
            report["summary"] = summarize_confirmation(confirmation, confirmations)
            def edges(label, plans, seed_offset):
                worker = None
                last = None
                evidence = report[label] = {}
                try:
                    for index, shape in enumerate(cases()):
                        l, d, p, kind, measured = shape
                        if measured:
                            continue
                        if last != (l, d):
                            if worker:
                                worker.close()
                            worker = evaluate.Worker(l, d, modules["baseline"], modules["combined"],
                                                     directory, settings, deadline)
                            last = (l, d)
                        fixture = make_fixture(l, d, p, kind, args.seed + seed_offset + index, 0)
                        for names in execution_groups(plans, shape):
                            checkpoint(label + "/" + case_key(shape) + "/" + names[0])
                            checked_pair(worker, fixture, baseline, plans[names[0]], index)
                            evidence.setdefault(case_key(shape), []).extend(names)
                        del fixture
                finally:
                    if worker:
                        worker.close()
            edges("edge_checks", confirmations, 2_000_000)
            report["edge_cases_passed"] = True
            edges("kernel_edge_checks", kernel_edge_plans({**all_plans, **confirmations}), 3_000_000)
            report["kernel_edge_cases_passed"] = True
        finally:
            report["elapsed_seconds"] = time.monotonic() - start
            for log in directory.rglob("*.log"):
                (args.output / log.relative_to(directory).as_posix().replace("/", "-")).write_bytes(log.read_bytes())


class context_worker:
    def __init__(self, *args):
        self.worker = evaluate.Worker(*args)
    def __enter__(self):
        return self.worker
    def __exit__(self, *args):
        self.worker.close()


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("/logs/agent/hicache-qualification"))
    parser.add_argument("--budget-seconds", type=int, default=6600)
    parser.add_argument("--screen-pairs", type=int, default=1)
    parser.add_argument("--confirm-pairs", type=int, default=5)
    parser.add_argument("--seed", type=int, default=192800)
    fixed = SOLUTION / "qualification/fixed-baseline.json"
    parser.add_argument("--baseline-plan", type=Path, default=fixed if fixed.exists() else None)
    fixed_confirm = SOLUTION / "qualification/fixed-confirmation-plans.json"
    parser.add_argument("--confirmation-plans", type=Path, default=fixed_confirm if fixed_confirm.exists() else None)
    args = parser.parse_args(argv)
    if not 300 <= args.budget_seconds <= 7000 or not 1 <= args.screen_pairs <= 5 or not 3 <= args.confirm_pairs <= 5:
        parser.error("Budget must be 300..7000 s; survey 1..5 pairs; confirmation 3..5 pairs")
    if not 0 <= args.seed < 2**61:
        parser.error("Seed must be a nonnegative integer below 2**61")
    args.fixed_plan = None
    args.fixed_confirmations = None
    if args.confirmation_plans:
        args.fixed_confirmations = json.loads(args.confirmation_plans.read_text())
        required = {"identity", "upstream", "launch_only", "staged_one_slot", "staged_two_slot", "simple_combo", "optimized_combo"}
        if set(args.fixed_confirmations) != required:
            parser.error("Frozen confirmation set must include every required profile")
        for plan in args.fixed_confirmations.values():
            validate_plan(plan)
            for l, d, p in GEOMETRIES:
                select(plan, l, d, p)
        args.fixed_plan = args.fixed_confirmations["identity"]
    if args.baseline_plan:
        plan = json.loads(args.baseline_plan.read_text())
        if args.fixed_plan is not None and plan != args.fixed_plan:
            parser.error("Baseline differs from frozen confirmation identity")
        args.fixed_plan = plan
    if args.fixed_plan is not None:
        validate_plan(args.fixed_plan)
        if (args.fixed_plan["rules"] or args.fixed_plan["default"]["form"] != "direct"
                or args.fixed_plan["default"]["entry"] != "writeback"):
            parser.error("Fixed baseline must be one global upstream direct-kernel launch")
    args.output.mkdir(parents=True, exist_ok=True)
    if (args.output / "qualification.json").exists():
        parser.error("Refusing to replace an existing measurement report")
    report = {"status": "running", "controls": [], "seed": args.seed,
              "budget_seconds": args.budget_seconds, "screen_pairs": args.screen_pairs,
              "confirm_pairs": args.confirm_pairs,
              "scope": "author qualification; no starter mutation or official baseline statistics"}
    def publish():
        evaluate.atomic_json(args.output / "qualification.json", report)
    try:
        run(args, report, publish)
        report.update(status="completed", stage="complete")
        code = 0
    except BudgetIncomplete as exc:
        report.update(status="incomplete_budget", error=str(exc))
        code = 4
    except evaluate.EnvironmentUnsupported as exc:
        report.update(status="environment_unsupported", error=str(exc))
        traceback.print_exc()
        code = 78
    except Exception as exc:
        report.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        traceback.print_exc()
        code = 1
    finally:
        publish()
        # Platform probes retain the submission even when the diagnostic fails.
        summary = SUBMISSION / "summary.md"
        summary.parent.mkdir(parents=True, exist_ok=True)
        summary.write_text("## Experiments\n\n```json\n" + json.dumps(report, indent=2) +
                           "\n```\n\n## Submitted solution\n\nUnchanged starter; author diagnostic only.\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
