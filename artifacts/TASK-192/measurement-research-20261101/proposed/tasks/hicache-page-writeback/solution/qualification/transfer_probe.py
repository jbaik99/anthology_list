"""One complete author experiment: all-case selection and independent confirmation.

Uses the original direct/staged interfaces and geometry-only selection.
Writes author evidence only; never changes the official starter submission.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import random
import statistics
import sys
import tempfile
import time
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qualify as q
from legacy_scope import regression_cases
from timing_stats import paired_speedup, trimmed_log_mean

BASELINE = q.direct(32, 128)
SOURCE_FILES = ("kernels.cu", "direct_vector.cuh", "warp_vector.cuh", "direct_methods.cuh", "gather_page.cuh")
NEW_ENTRIES = ("direct_page_stream4", "direct_page_stream8", "direct_shared_pipeline")
OPTIMIZED_ENTRIES = (*NEW_ENTRIES, "gather_warp", "gather_page_reuse")
SIMPLE = ("baseline", "launch_128", "previous_best", "vector_128", "vector_256", "staged_1", "staged_2")
SCREEN_PAIRS, CONFIRM_PAIRS = 2, 6
SCREEN_WARMUPS, CONFIRM_WARMUPS = 1, 2
PERFORMANCE = tuple(shape for shape in q.cases() if shape[4])
# Additional geometries do not contribute to the task score or plan selection.
GENERALIZATION = ((7, 768, 3, "scattered", True), (24, 768, 11, "permuted", True),
                  (48, 1536, 17, "contiguous", True))
# The proposal's 24-case workload has six cases already in PERFORMANCE. Keep
# every remaining geometry visible as a separate diagnostic without changing
# the current task metric or selecting methods from these measurements.
PROPOSAL_EXTRA = tuple((32, 256, 8, mode, True)
                       for mode in ("contiguous", "permuted", "scattered")) + tuple(regression_cases())
RECOVERY_PAIRS, RECOVERY_WARMUPS = 4, 2


def staged(slots, entry="gather"):
    return {"version": 1, "rules": [], "default": {
        "form": "staged", "entry": entry, "blocks": 128, "threads": 256,
        "slots": slots, "chunk_bytes": (256 << 20) // slots}}


def plans():
    result = {"launch_128": q.direct(128, 128),
              "previous_best": json.loads((q.SOLUTION / "qualification/research-existing-plan.json").read_text()),
              "vector_128": q.direct(128, 256, "direct_vector"),
              "vector_256": q.direct(256, 256, "direct_vector"),
              "staged_1": staged(1), "staged_2": staged(2)}
    result.update({name: q.direct(32, 128, name) for name in NEW_ENTRIES})
    # Restore the previously measured kernel, not only its flat-gather control.
    # Keep twelve profiles: replace the three larger direct configurations with
    # historical staging controls and the page-reuse gather. All methods still
    # receive the complete 24-case matrix; this does not change the workload.
    result["staged_page_2"] = staged(2, "gather_page_reuse")
    result.update({f"staged_warp_{slots}": staged(slots, "gather_warp") for slots in (1, 2)})
    for plan in result.values():
        q.validate_plan(plan)
        for l, d, p, *_ in (*PERFORMANCE, *GENERALIZATION):
            q.select(plan, l, d, p)
    return result


def recovery_plans():
    """Compare the submitted method with the obvious vector control and deeper designs."""
    available = plans()
    reference = json.loads((q.SOLUTION / "reference/row_plan.json").read_text())
    q.validate_plan(reference)
    previous = copy.deepcopy(reference)
    for rule in previous["rules"]:
        rule["execute"]["entry"] = "direct_subwarp8"
    q.validate_plan(previous)
    return {"identity": copy.deepcopy(BASELINE),
            "vector_128": available["vector_128"],
            "reference_subwarp8": previous,
            "reference_rows16": reference,
            "staged_warp_2": available["staged_warp_2"],
            "direct_shared_pipeline": available["direct_shared_pipeline"]}


def summarize(records, name):
    rows = {}
    for key, values in records.items():
        row = values[name]
        speedup, orders = paired_speedup(row["pairs"])
        rows[key] = {"speedup": speedup, "order_medians": orders,
                     "baseline_ms": 1000 * statistics.median(p["runs"]["0"]["seconds"] for p in row["pairs"]),
                     "candidate_ms": 1000 * statistics.median(p["runs"]["1"]["seconds"] for p in row["pairs"])}
    return {"geomean": q.geometric(row["speedup"] for row in rows.values()),
            "worst_case": min(row["speedup"] for row in rows.values()),
            "regressions": [k for k, v in rows.items() if v["speedup"] < 1.],
            "per_case": rows}


def recovery_assessment(initial, confirmation, candidates, disqualified, target):
    if "vector_128" not in candidates or "identity" not in candidates:
        raise ValueError("Recovery requires identity and flat-vector controls")
    expected = {q.case_key(shape) for shape in PERFORMANCE}
    result = {}
    for name in candidates:
        if name in disqualified:
            result[name] = {"valid": False, "reason": disqualified[name]}
            continue
        for records, count in ((initial, RECOVERY_PAIRS), (confirmation, CONFIRM_PAIRS)):
            if set(records) != expected or any(
                len(row.get(name, {}).get("pairs", [])) != count for row in records.values()
            ):
                raise ValueError("Fixed recovery comparison requires every case and pair")
        first, second = summarize(initial, name), summarize(confirmation, name)
        result[name] = {"valid": True, "initial": first, "confirmation": second,
                        "aggregate_ratio_confirmation_to_initial": second["geomean"] / first["geomean"],
                        "target_reached_in_both_passes": min(first["geomean"], second["geomean"]) >= target}
    if result["identity"]["valid"] and result["vector_128"]["valid"]:
        def identity_noise(records, count):
            # Each noise sample contains both orders. First-call asymmetry
            # must not become apparent identity noise after order balancing.
            pairs = [q.geometric(math.sqrt(row["identity"]["ratios"][i] *
                                          row["identity"]["ratios"][i + 1])
                                 for row in records.values()) for i in range(0, count, 2)]
            deviations = sorted(abs(value - 1.) for value in pairs)
            position = .95 * (len(deviations) - 1)
            low, high = math.floor(position), math.ceil(position)
            return deviations[low] + (deviations[high] - deviations[low]) * (position - low)
        noise = max(identity_noise(initial, RECOVERY_PAIRS),
                    identity_noise(confirmation, CONFIRM_PAIRS))
        for name, profile in result.items():
            if not profile["valid"] or name in ("identity", "vector_128"):
                continue
            initial_gain = profile["initial"]["geomean"] / result["vector_128"]["initial"]["geomean"]
            confirmed_gain = profile["confirmation"]["geomean"] / result["vector_128"]["confirmation"]["geomean"]
            lower = confidence_lower(confirmation, name, relative_to="vector_128")
            profile["comparison_to_vector"] = {
                "initial_ratio": initial_gain, "confirmation_ratio": confirmed_gain,
                "bootstrap_95_lower": lower,
                "separated_from_identity_noise": min(initial_gain, confirmed_gain) - 1 > 10 * noise
                                                and lower > 1.,
                "per_case_confirmation_ratio": {key: profile["confirmation"]["per_case"][key]["speedup"] /
                    result["vector_128"]["confirmation"]["per_case"][key]["speedup"]
                    for key in expected}}
    else:
        noise = None
    return {"profiles": result, "target_speedup": target, "identity_p95_deviation": noise,
            "full_suite_qualified": False,
            "scope": "Fixed whole-matrix comparison on one hosted node; no selected submission, "
                     "official reward, second-host confirmation or headroom claim."}


def choose_plans(records, candidates, disqualified):
    if set(records) != {q.case_key(shape) for shape in PERFORMANCE}:
        raise ValueError("Selection requires all 24 cases")
    ranking = {"baseline": {"geomean": 1., "selection_anchor_only": True}}
    for name in candidates:
        if name in disqualified:
            continue
        if not all(len(row.get(name, {}).get("pairs", [])) == SCREEN_PAIRS for row in records.values()):
            raise ValueError("Incomplete screen cannot select a candidate")
        ranking[name] = summarize(records, name)
    chosen, profiles, aggregates = {"identity": BASELINE}, {}, {}
    for label, eligible in (("simple", SIMPLE), ("optimized", tuple(ranking))):
        recipe, selected, gains = copy.deepcopy(BASELINE), {}, []
        for l, d, p in q.GEOMETRIES:
            keys = [q.case_key((l, d, p, mode)) for mode in ("contiguous", "permuted", "scattered")]
            def speedup(name):
                return 1. if name == "baseline" else q.geometric(ranking[name]["per_case"][k]["speedup"] for k in keys)
            name = max((n for n in eligible if n in ranking), key=lambda n: (speedup(n), n))
            selected[f"{l}/{d}/{p}"] = name
            gains.append(speedup(name))
            execution = q.select(BASELINE if name == "baseline" else candidates[name], l, d, p)
            recipe["rules"].append({"when": {"L": l, "D": d, "pages": p}, "execute": copy.deepcopy(execution)})
        chosen[label], profiles[label] = recipe, selected
        aggregates[label] = q.geometric(gains)  # three equally weighted mappings per geometry
    improves = (aggregates["optimized"] > max(1., aggregates["simple"]) and
                any(n != "baseline" and candidates[n]["default"]["entry"] in OPTIMIZED_ENTRIES
                    for n in profiles["optimized"].values()))
    if improves:
        # Additional geometries must exercise an optimized method, not silently measure
        # the baseline fallback. Choose the default using ALL screening cases,
        # before observing any confirmation or additional-geometry measurements.
        general = max((n for n in candidates if n in ranking and
                       candidates[n]["default"]["entry"] in OPTIMIZED_ENTRIES),
                      key=lambda n: (ranking[n]["geomean"], n))
        chosen["optimized"]["default"] = copy.deepcopy(candidates[general]["default"])
        profiles["optimized"]["default"] = general
    return chosen, profiles, ranking, improves


def confidence_bounds(records, name, samples=2000, relative_to=None):
    # Deterministic within-case resampling; this is an author uncertainty
    # estimate, never the task metric, reward, or an across-host guarantee.
    rng = random.Random(192861)
    cases = []
    for row in records.values():
        pairs = row[name]["pairs"]
        paired_speedup(pairs)  # Validate raw timing and balanced counts once.
        reference = row[relative_to]["pairs"] if relative_to else None
        if reference is not None:
            paired_speedup(reference)
            if [p["order"] for p in pairs] != [p["order"] for p in reference]:
                raise ValueError("Compared profiles must use the same execution orders")
        strata = []
        for side in (0, 1):
            indices = [i for i, pair in enumerate(pairs) if pair["order"][0] == side]
            ratios = [pairs[i]["runs"]["0"]["seconds"] / pairs[i]["runs"]["1"]["seconds"] for i in indices]
            refs = [reference[i]["runs"]["0"]["seconds"] / reference[i]["runs"]["1"]["seconds"] for i in indices] if reference else None
            strata.append((ratios, refs))
        cases.append(strata)
    def sample(strata):
        order_ratios = []
        for ratios, refs in strata:
            indices = rng.choices(range(len(ratios)), k=len(ratios))
            value = trimmed_log_mean([ratios[i] for i in indices])
            order_ratios.append(math.exp(value - trimmed_log_mean([refs[i] for i in indices])) if refs else math.exp(value))
        return math.sqrt(order_ratios[0] * order_ratios[1])
    values = sorted(q.geometric(sample(case) for case in cases) for _ in range(samples))
    return values[int(.025 * samples)], values[int(.975 * samples)]


def confidence_lower(records, name, samples=2000, relative_to=None):
    return confidence_bounds(records, name, samples, relative_to)[0]


def assessment(confirmation, generalization, target):
    if set(confirmation) != {q.case_key(shape) for shape in PERFORMANCE}:
        raise ValueError("Qualification requires all 24 confirmation cases")
    if set(generalization) != {q.case_key(shape) for shape in GENERALIZATION}:
        raise ValueError("Qualification requires the declared additional geometries")
    result = {name: summarize(confirmation, name) for name in ("identity", "simple", "optimized")}
    lengths = {len(row[name]["pairs"]) for row in confirmation.values()
               for name in ("identity", "simple", "optimized")}
    if lengths != {CONFIRM_PAIRS}:
        raise ValueError("Confirmation requires six pairs for every case and plan")
    identity_pairs = [q.geometric(math.sqrt(row["identity"]["ratios"][i] *
                                          row["identity"]["ratios"][i + 1])
                                  for row in confirmation.values())
                      for i in range(0, CONFIRM_PAIRS, 2)]
    deviations = sorted(abs(value - 1) for value in identity_pairs)
    position = .95 * (len(deviations) - 1)
    low, high = math.floor(position), math.ceil(position)
    noise = deviations[low] + (deviations[high] - deviations[low]) * (position - low)
    gain = result["optimized"]["geomean"] - 1
    further = result["optimized"]["geomean"] / result["simple"]["geomean"] - 1
    lower = confidence_lower(confirmation, "optimized")
    beyond_simple = confidence_lower(confirmation, "optimized", relative_to="simple")
    target_met = result["optimized"]["geomean"] >= target
    above_noise = gain > 10 * noise
    further_demonstrated = further > 10 * noise and beyond_simple > 1.
    failures = []
    # S0=1.20 is a provisional proposal prior, not an author qualification gate.
    # Report attainment separately; task headroom depends on measured gains and
    # their separation from noise/simple methods, not this provisional number.
    if not above_noise:
        failures.append("aggregate_gain_not_separated_from_identity_noise")
    if not further_demonstrated:
        failures.append("further_gain_over_simple_not_established")
    result.update(identity_pair_geomeans=identity_pairs, identity_p95_deviation=noise,
                  bootstrap_95_lower=lower, target_speedup=target,
                  generalization=summarize(generalization, "optimized"),
                  full_suite_qualified=above_noise and further_demonstrated,
                  failure_reasons=failures, target_established=target_met,
                  target_role="provisional engineering prior; final target comes from valid calibration",
                  simple_comparison_95_lower=beyond_simple, speedup_over_simple=further + 1,
                  qualification_scope="one hosted node only; two-host repeatability and official calibration remain unverified",
                  headroom_note="Author safeguard: gains must exceed ten times observed identity p95 deviation. "
                                "Per-case regressions are reported, not hidden or turned into new scoring gates.")
    return result


def run(args, report, publish):
    if q.os.geteuid() != 0:
        raise RuntimeError("Run inside the hosted task image as root")
    started = time.monotonic()
    deadline = started + args.budget_seconds
    settings = json.loads((q.RUNTIME / "settings.json").read_text())
    settings.update(json.loads((q.SOLUTION / "qualification/target.json").read_text()))
    comparison = getattr(args, "comparison", "selection")
    candidates = recovery_plans() if comparison == "recovery" else plans()
    active_new_entries = tuple(entry for entry in NEW_ENTRIES if any(
        recipe["default"]["entry"] == entry for recipe in candidates.values()))
    report.update(plans=candidates, baseline=BASELINE, hardware=q.evaluate.hardware_info(),
                  toolchain=q.evaluate.toolchain_info(), host_access=q.host_receipt.collect(q.evaluate),
                  target_speedup=settings["target_speedup"], disqualified={}, comparison=comparison)
    base_files, base_plan = q.read_submission(q.RUNTIME.parent / "starter")
    if base_plan != BASELINE:
        raise ValueError("Installed starter differs from the frozen comparison baseline")
    # This historical fixed comparison still measures the preserved row-owned
    # control. Its receipt identifies that control, not the new TMA reference.
    # The official_evidence tool compares the final reference through artifacts.
    reference_files = {
        "kernels.cu": base_files["kernels.cu"] + '\n#include "row_copy.cuh"\n',
        "subwarp.cuh": (q.SOLUTION / "comparator/subwarp.cuh").read_text(),
        "row_copy.cuh": (q.SOLUTION / "reference/row_copy.cuh").read_text(),
        "plan.json": (q.SOLUTION / "reference/row_plan.json").read_text()}
    report["reference_sha256"] = hashlib.sha256(json.dumps(reference_files, sort_keys=True).encode()).hexdigest()
    combined = {"kernels.cu": base_files["kernels.cu"] + "\n" + "\n".join(
        (q.SOLUTION / "comparator" / name).read_text() for name in SOURCE_FILES)
        + '\n#include "rows_experiment.cuh"\n#include "row_copy.cuh"\n',
        "subwarp.cuh": (q.SOLUTION / "comparator/subwarp.cuh").read_text(),
        "row_copy.cuh": (q.SOLUTION / "reference/row_copy.cuh").read_text(),
        "rows_experiment.cuh": (q.SOLUTION / "comparator/rows_experiment.cuh").read_text()}
    report["source_sha256"] = hashlib.sha256(json.dumps(combined, sort_keys=True).encode()).hexdigest()
    report["runtime_sha256"] = hashlib.sha256(b"".join(
        p.relative_to(q.RUNTIME).as_posix().encode() + b"\0" + p.read_bytes()
        for p in sorted(q.RUNTIME.rglob("*")) if p.is_file() and "__pycache__" not in p.parts)).hexdigest()
    frozen = getattr(args, "confirm_from", None)
    if comparison == "recovery" and frozen is not None:
        raise ValueError("Fixed recovery comparison does not reuse selected plans")
    if frozen is not None:
        frozen = json.loads(frozen.read_text())
        for field in ("source_sha256", "runtime_sha256", "baseline", "target_speedup"):
            if frozen[field] != report[field]:
                raise ValueError(f"Frozen confirmation differs in {field}")
        chosen = frozen["selected_plans"]
        if set(chosen) != {"identity", "simple", "optimized"} or chosen["identity"] != BASELINE:
            raise ValueError("Frozen plans need the same identity, simple and optimized controls")
        if frozen.get("status") not in ("qualified", "headroom_not_established", "target_not_established"):
            raise ValueError("A completed selection and confirmation are required for replay")
        for plan in chosen.values():
            q.validate_plan(plan)
        report["confirmation_replayed_from"] = str(args.confirm_from)
    max_pair_cost = 1.

    def checkpoint(stage):
        report.update(stage=stage, elapsed_seconds=time.monotonic() - started)
        publish()
        print(f"TRANSFER_STAGE {stage} elapsed={report['elapsed_seconds']:.1f}s "
              f"remaining={deadline-time.monotonic():.1f}s", flush=True)
        if deadline - time.monotonic() < max(90, 1.5 * max_pair_cost):
            raise q.BudgetIncomplete("Budget reserve reached; partial evidence retained, no qualification claim")

    def checked(worker, fixture, plan, index, identity=False):
        nonlocal max_pair_cost
        checkpoint(report["stage"])
        begin = time.monotonic()
        result = q.checked_pair(worker, fixture, BASELINE, plan, index, identity)
        max_pair_cost = max(max_pair_cost, time.monotonic() - begin)
        report["completed_pairs"] += 1
        return result

    with tempfile.TemporaryDirectory(prefix="hicache-transfer-") as temporary:
        directory = Path(temporary)
        directory.chmod(0o711)
        try:
            checkpoint("admission")
            report["memory_admission"] = q.evaluate.preflight_memory(directory, deadline)
            q.evaluate.require_gen5_x16(report["memory_admission"])
            modules = {}
            for name, files in (("baseline", base_files), ("combined", combined),
                               ("negative", {"kernels.cu": (q.SOLUTION / "negative_controls/kernels.cu").read_text()})):
                checkpoint("compile/" + name)
                modules[name] = q.evaluate.compile_sources(files, directory / name, settings, name)
            with q.context_worker(16, 256, modules["baseline"], modules["negative"], directory, settings, deadline) as worker:
                for name in q.NEGATIVES:
                    checkpoint("negative/" + name)
                    fixture = q.make_fixture(16, 256, 4, "scattered", 192861, 0)
                    try:
                        checked(worker, fixture, q.direct(128, 128, name), 0)
                    except q.evaluate.InvalidSubmission as exc:
                        if "Destination mismatch" not in str(exc):
                            raise
                        report["controls"].append({"name": name, "rejected": str(exc)})
                    else:
                        raise RuntimeError("Negative control accepted: " + name)
                del fixture

            # Correctness admission precedes performance measurement. Exercise every
            # entry point, including ones selected only by geometry-specific rules.
            edge_plans = q.kernel_edge_plans(candidates)
            def check_edges(layers, width, cases, recipes, seed_base):
                worker = q.evaluate.Worker(layers, width, modules["baseline"], modules["combined"], directory, settings, deadline)
                try:
                    for p, mode in cases:
                        fixture = q.make_fixture(layers, width, p, mode, seed_base + p, 1)
                        if mode == "scattered" and p > 1:
                            fixture.src_pages[1] = fixture.src_pages[0]
                        for name, plan in recipes.items():
                            entry = plan["default"]["entry"]
                            affected = [n for n, recipe in candidates.items()
                                        if any(e["entry"] == entry for e in
                                               [recipe["default"], *(r["execute"] for r in recipe["rules"])])]
                            if all(n in report["disqualified"] for n in affected):
                                continue
                            checkpoint(f"edge/{entry}/{layers}/{width}/{p}")
                            try:
                                checked(worker, fixture, plan, p)
                            except q.evaluate.InvalidSubmission as exc:
                                for n in affected:
                                    report["disqualified"][n] = {"edge": [layers, width, p, mode], "entry": entry, "reason": str(exc)}
                                report["edges"].append({"profile": name, "pages": p, "correct": False, "reason": str(exc)})
                                worker.close()
                                worker = q.evaluate.Worker(layers, width, modules["baseline"], modules["combined"], directory, settings, deadline)
                            else:
                                report["edges"].append({"profile": name, "pages": p, "correct": True})
                            publish()
                        del fixture
                finally:
                    worker.close()

            check_edges(7, 768, ((0, "contiguous"), (1, "boundary"), (3, "boundary"), (5, "scattered")),
                        edge_plans, 3_192900)
            check_edges(1, 256, tuple((p, "scattered") for p in (31, 32, 33, 64, 65, 127, 128)),
                        {n: q.direct(3, 128, n) for n in active_new_entries}, 4_192900)

            def matrix(label, shapes, recipes, pairs, warmups, seed_base, bucket, *, screen=False):
                records = report[label] = {}
                worker, last = None, None
                try:
                    for number, shape in enumerate(shapes):
                        l, d, p, mode, _ = shape
                        key = q.case_key(shape)
                        if (l, d) != last:
                            if worker:
                                worker.close()
                            worker = q.evaluate.Worker(l, d, modules["baseline"], modules["combined"], directory, settings, deadline)
                            last = l, d
                        row = records[key] = {n: {"pairs": [], "warmups": [], "ratios": []} for n in recipes}
                        for repeat in range(warmups + pairs):
                            seed = seed_base + number * 100 + repeat
                            fixture = q.make_fixture(l, d, p, mode, seed, bucket)
                            names = list(recipes)
                            if repeat % 2:
                                names.reverse()
                            # Repeat identical selected plans only once. The
                            # actual module-0 identity always remains separate.
                            done = {}
                            for name in names:
                                if name in report["disqualified"]:
                                    continue
                                signature = (name == "identity", json.dumps(recipes[name], sort_keys=True))
                                checkpoint(f"{label}/{key}/{repeat}/{name}")
                                if signature in done:
                                    pair = copy.deepcopy(done[signature])
                                    pair["same_execution_as"] = pair.pop("profile")
                                else:
                                    try:
                                        pair = checked(worker, fixture, recipes[name], repeat,
                                                       identity=name == "identity" or recipes[name] == BASELINE)
                                    except q.evaluate.InvalidSubmission as exc:
                                        if not screen:
                                            raise
                                        report["disqualified"][name] = {"case": key, "reason": str(exc)}
                                        worker.close()
                                        worker = q.evaluate.Worker(l, d, modules["baseline"], modules["combined"], directory, settings, deadline)
                                        publish()
                                        continue
                                    done[signature] = {**pair, "profile": name}
                                pair["seed"] = seed
                                row[name]["warmups" if repeat < warmups else "pairs"].append(pair)
                                if repeat >= warmups:
                                    row[name]["ratios"].append(pair["ratio"])
                                publish()
                            del fixture
                        report.setdefault("diagnostics", {})[label + "/" + key] = worker.diagnostics()
                        if not screen and label == "confirmation" and mode == "scattered":
                            checkpoint("link/" + key)
                            report.setdefault("contiguous_copy", {})[key] = worker.link_reference(p)
                        publish()
                finally:
                    if worker:
                        worker.close()
                return records

            if comparison == "recovery":
                # Freeze all profiles before seeing measurements. Both passes
                # use the same plans on every case, fresh contexts and independent
                # fixtures; within each pass all profiles receive identical inputs.
                q.evaluate.atomic_json(args.output / "fixed-plans.json", candidates)
                (args.output / "fixed-kernels.cu").write_text(combined["kernels.cu"])
                for header in ("subwarp.cuh", "rows_experiment.cuh", "row_copy.cuh"):
                    (args.output / header).write_text(combined[header])
                initial = matrix("recovery_initial", PERFORMANCE, candidates,
                                 RECOVERY_PAIRS, RECOVERY_WARMUPS, 192900, 0, screen=True)
                confirmation = matrix("recovery_confirmation", PERFORMANCE, candidates,
                                      CONFIRM_PAIRS, CONFIRM_WARMUPS, 1_192900, 1, screen=True)
                matrix("proposal_extra", PROPOSAL_EXTRA, candidates, 1, 0, 2_192900, 1, screen=True)
                report["assessment"] = recovery_assessment(initial, confirmation, candidates,
                                                           report["disqualified"], settings["target_speedup"])
                report.update(status="recovery_comparison_complete", full_suite_qualified=False)
                return

            if frozen is None:
                screen = matrix("screen", PERFORMANCE, candidates, SCREEN_PAIRS, SCREEN_WARMUPS, 192900, 0, screen=True)
                chosen, winners, ranking, improves = choose_plans(screen, candidates, report["disqualified"])
                report.update(selected_profiles=winners, selected_plans=chosen, screen_ranking=ranking)
                publish()
                if not improves:
                    report.update(status="no_improving_candidate", full_suite_qualified=False,
                                  stop_reason="No optimized method beats the baseline and simple combination; confirmation skipped")
                    return
            else:
                chosen = frozen["selected_plans"]
                report.update(selected_plans=chosen, selected_profiles=frozen["selected_profiles"])
            q.evaluate.atomic_json(args.output / "selected-plans.json", chosen)
            # Freeze source and plans BEFORE independent confirmation.
            (args.output / "selected-kernels.cu").write_text(combined["kernels.cu"])
            publish()
            confirmation = matrix("confirmation", PERFORMANCE, chosen, CONFIRM_PAIRS, CONFIRM_WARMUPS, 1_192900, 1)
            additional = matrix("generalization", GENERALIZATION, chosen, CONFIRM_PAIRS, CONFIRM_WARMUPS, 2_192900, 1)

            report["assessment"] = assessment(confirmation, additional, settings["target_speedup"])
            if any(name in report["disqualified"] for name in SIMPLE):
                report["assessment"]["full_suite_qualified"] = False
                report["assessment"]["failure_reasons"].append("simple_comparator_failed_correctness")
            report["full_suite_qualified"] = report["assessment"]["full_suite_qualified"]
        finally:
            report["logs_tail"] = {p.relative_to(directory).as_posix(): p.read_text(errors="replace")[-16000:]
                                   for p in directory.rglob("*.log")}
            report["elapsed_seconds"] = time.monotonic() - started


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--budget-seconds", type=int, default=4800)
    parser.add_argument("--output", type=Path, default=Path("/logs/agent/hicache-transfer"))
    parser.add_argument("--confirm-from", type=Path, help="Completed report whose source, runtime and selected plans must match")
    parser.add_argument("--comparison", choices=("selection", "recovery"), default="selection",
                        help="Recovery compares frozen profiles twice across all 24 cases without selecting a submission")
    args = parser.parse_args(argv)
    if args.comparison == "recovery" and args.confirm_from is not None:
        parser.error("--comparison recovery cannot use --confirm-from")
    if not 300 <= args.budget_seconds <= 4800:
        parser.error("Budget must be 300..4800 seconds")
    args.output.mkdir(parents=True, exist_ok=True)
    if (args.output / "transfer-report.json").exists():
        parser.error("Refusing to replace existing measurements")
    report = {"status": "running", "full_suite_qualified": False, "completed_pairs": 0,
              "budget_seconds": args.budget_seconds, "controls": [], "edges": [],
              "scope": "author comparison; not official baseline calibration or candidate reward"}
    def publish():
        q.evaluate.atomic_json(args.output / "transfer-report.json", report)
    try:
        run(args, report, publish)
        if report.get("status") not in ("no_improving_candidate", "recovery_comparison_complete"):
            report["status"] = ("qualified" if report["full_suite_qualified"] else
                                "headroom_not_established" if report["assessment"]["target_established"] else
                                "target_not_established")
        code = 0
    except q.BudgetIncomplete as exc:
        report.update(status="incomplete_budget", error=str(exc), full_suite_qualified=False)
        code = 4
    except q.evaluate.EnvironmentUnsupported as exc:
        report.update(status="environment_unsupported", error=str(exc), full_suite_qualified=False)
        code = 78
    except Exception as exc:
        report.update(status="failed", error=f"{type(exc).__name__}: {exc}", full_suite_qualified=False)
        traceback.print_exc()
        code = 1
    finally:
        publish()
        print("TRANSFER_RESULT " + json.dumps({k: report[k] for k in ("status", "full_suite_qualified", "completed_pairs")}), flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
