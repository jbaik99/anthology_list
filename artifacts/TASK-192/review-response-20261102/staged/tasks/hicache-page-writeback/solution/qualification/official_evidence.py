"""Read official artifact ZIPs; compare fixed submissions without rescoring.

Usage: python official_evidence.py --identity BASELINE.zip --vector VECTOR.zip
       --reference ROWS.zip --output evidence.json
No GPU work, files in the task, targets, or evaluation results are changed.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import statistics
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "environment/workspace/runtime"))
from fixtures import cases, regression_cases
from timing_stats import pair_count, summarize_pairs
from stability import CONTROL_PAIRS, CONTROL_WARMUPS, summarize_identity, summarize_controls


def read_collection(path):
    expected = {(l, d, p, k) for l, d, p, k, measured in cases() if measured}
    large = {(l, d, p, k) for l, d, p, k, _ in regression_cases()}
    rows, uuids, submissions, protocols, baselines = [], set(), set(), set(), set()
    with zipfile.ZipFile(path) as archive:
        details = [n for n in archive.namelist() if n.endswith("/details.json")]
        if len(details) != 6:
            raise ValueError("A complete official collection needs six evaluations")
        for name in sorted(details):
            report = json.loads(archive.read(name))
            reward = json.loads(archive.read(name.removesuffix("details.json") + "reward.json"))
            if report["status"] != "valid" or reward["invalid"] != 0:
                raise ValueError("Every official evaluation must be valid")
            if report.get("timing_representative") is not True or report.get("pcie_link_warning"):
                raise ValueError("Qualification requires explicitly representative Gen5 timing")
            protocol = dict(report["timing_protocol"])
            identifier = protocol.pop("sha256")
            if hashlib.sha256(json.dumps(protocol, sort_keys=True).encode()).hexdigest() != identifier:
                raise ValueError("Protocol receipt is inconsistent")
            if protocol["version"] != "trusted-order-quantile-v9-cpu-observation":
                raise ValueError("Old timing protocol cannot qualify the repair")
            controls = report["stability_controls"]
            expected_controls = {(l, d, phase) for l, d, p, k in expected
                                 for phase in ("before", "after")}
            seen_controls = set()
            for control in controls:
                key = (control["L"], control["D"], control["phase"])
                pages = max(p for l, d, p, k in expected if (l, d) == key[:2])
                if (not control["trusted_only"] or control["pages"] != pages
                        or control["mapping"] != "contiguous" or key in seen_controls):
                    raise ValueError("Malformed trusted identity control")
                seen_controls.add(key)
                if len(control["warmup_pairs"]) != CONTROL_WARMUPS:
                    raise ValueError("Missing identity warm-up pairs")
                count = pair_count(protocol["settings"], 2 * key[0] * key[1] * pages * 64 * 2)
                calculated = summarize_identity(control["pairs"], count)
                if not calculated["passed"] or calculated != control["summary"]:
                    raise ValueError("Unstable or inconsistent identity control")
            aggregate_control = summarize_controls(controls)
            if (seen_controls != expected_controls or not aggregate_control["passed"]
                    or aggregate_control != report["stability_summary"]):
                raise ValueError("Missing or inconsistent full-suite stability controls")
            protocols.add(identifier)
            submissions.add(report["submission_sha256"])
            baselines.add(report["baseline_sha256"])
            match = re.search(r"GPU UUID\s*:\s*(GPU-[A-Za-z0-9-]+)", report["hardware"]["gpu"]["stdout"])
            if not match:
                raise ValueError("Missing physical GPU UUID")
            uuids.add(match[1])
            primary, regressions, orders, edges = {}, {}, {}, 0
            order_diagnostics = []
            for case in report["cases"]:
                key = (case["L"], case["D"], case["pages"], case["mapping"])
                if not case["measured"]:
                    edges += 1
                    continue
                is_large = case["role"] == "regression"
                if case["scored"] == is_large:
                    raise ValueError("Invalid primary/regression role")
                payload = 2 * case["L"] * case["D"] * case["pages"] * 64 * 2
                count = pair_count(protocol["settings"], payload, is_large)
                if len(case["pairs"]) != count or len(case["warmup_pairs"]) != 2:
                    raise ValueError("Missing timed or warm-up pairs")
                summary = summarize_pairs(case["pairs"])
                if not math.isclose(summary["speedup"], case["speedup"], rel_tol=1e-12):
                    raise ValueError("Recorded metric disagrees with raw pairs")
                target = regressions if is_large else primary
                if key in target:
                    raise ValueError("Duplicate case")
                target[key] = summary["speedup"]
                orders["/".join(map(str, key))] = summary["order_medians"]
                for pair in case["pairs"]:
                    first, second = map(str, pair["order"])
                    order_diagnostics.append(pair["runs"][first]["seconds"] / pair["runs"][second]["seconds"])
            if set(primary) != expected or set(regressions) != large or edges != 4:
                raise ValueError("Incomplete workload coverage")
            speedup = math.exp(statistics.mean(math.log(s) for s in primary.values()))
            if not math.isclose(speedup, reward["speedup"], rel_tol=1e-12):
                raise ValueError("Aggregate disagrees with official result")
            rows.append({"artifact_path": name, "gpu_uuid": match[1],
                         "speedup": speedup, "reward": reward["reward"],
                         "first_second_median": statistics.median(order_diagnostics),
                         "order_medians_by_case": orders,
                         "per_case": {"/".join(map(str, k)): v for k, v in primary.items()},
                         "large_case_speedups": {"/".join(map(str, k)): v for k, v in primary.items()
                                                  if k[0]*k[1]*k[2]*256 >= 128 << 20}})
    if len(uuids) < 3 or len(submissions) != 1 or len(protocols) != 1 or len(baselines) != 1:
        raise ValueError("Need one fixed submission/protocol/baseline on at least three GPUs")
    return {"protocol_sha256": protocols.pop(), "submission_sha256": submissions.pop(),
            "baseline_sha256": baselines.pop(), "gpu_uuids": sorted(uuids), "evaluations": rows}


def compare(identity, vector, reference):
    reports = (identity, vector, reference)
    for field in ("protocol_sha256", "baseline_sha256"):
        if len({report[field] for report in reports}) != 1:
            raise ValueError(f"Collections differ in {field}")
    values = [[r["speedup"] for r in report["evaluations"]] for report in reports]
    noise = max(abs(s - 1) for s in values[0])
    separation = min(values[2]) - max(1., max(values[0]), max(values[1]))
    # The proposal's author safeguard: margin at least 10x observed identity
    # deviation. This is diagnostic, never a new scoring or acceptance rule.
    spreads = {}
    for name, report in zip(("identity", "vector", "reference"), reports):
        records = report["evaluations"]
        spreads[name] = {key: {
            "min": min(r["per_case"][key] for r in records),
            "max": max(r["per_case"][key] for r in records),
            "sample_std": statistics.stdev(r["per_case"][key] for r in records),
        } for key in records[0]["per_case"]}
    conservative_case_gaps = {key: (
        min(r['per_case'][key] for r in reference['evaluations']) -
        max(1., max(r['per_case'][key] for r in identity['evaluations']),
            max(r['per_case'][key] for r in vector['evaluations'])))
        for key in reference['evaluations'][0]['per_case']}
    profile_spans = {name: max(series) - min(series)
                     for name, series in zip(('identity', 'vector', 'reference'), values)}
    keys = reference['evaluations'][0]['per_case']
    control_envelope = math.exp(statistics.mean(math.log(max(
        1., max(r['per_case'][key] for r in identity['evaluations']),
        max(r['per_case'][key] for r in vector['evaluations']))) for key in keys))
    reference_envelope = math.exp(statistics.mean(math.log(min(
        r['per_case'][key] for r in reference['evaluations'])) for key in keys))
    # Author-side evidence only: no target or reward configuration is changed.
    # Use the worst per-case reference and the best baseline/vector envelope,
    # so a poor vector result on one workload cannot manufacture headroom.
    margin = max(10 * noise, 3 * max(profile_spans.values()))
    attainable = math.floor(reference_envelope * 10000) / 10000
    identity_cases_within_bound = all(abs(value - 1) <= .01
        for row in identity['evaluations'] for value in row['per_case'].values())
    identity_aggregate_within_bound = all(abs(value - 1) <= .003 for value in values[0])
    identity_within_bounds = identity_cases_within_bound and identity_aggregate_within_bound
    target_supported = identity_within_bounds and attainable > control_envelope + margin
    target_proposal = {
        'author_diagnostic_only': True,
        'supported': target_supported,
        'target_speedup': attainable if target_supported else None,
        'best_baseline_or_vector_case_envelope': control_envelope,
        'worst_reference_case_envelope': reference_envelope,
        'required_separation_margin': margin,
        'identity_cases_within_one_percent': identity_cases_within_bound,
        'identity_aggregates_within_point_three_percent': identity_aggregate_within_bound,
        'profile_spans': profile_spans,
        'basis': 'A rounded-down speedup achieved by every recorded reference evaluation; '
                'above the best per-case control envelope by at least ten times identity '
                'deviation and three times each profile range. Not a grading rule or '
                'review approval. Calibration still determines the final target.',
    }
    return {"identity": identity, "vector": vector, "reference": reference,
            "per_case_host_spreads": spreads,
            "per_case_reference_min_minus_best_baseline_or_vector_max": conservative_case_gaps,
            "signed_identity_range": [min(values[0]) - 1, max(values[0]) - 1],
            "reference_min_minus_best_baseline_or_vector_max": separation,
            "gap_exceeds_ten_times_identity_deviation": separation > 10 * noise,
            "reference_geomean": math.exp(statistics.mean(math.log(s) for s in values[2])),
            "target_proposal": target_proposal,
            "note": "Actual official rewards are retained, not recalculated. "
                    "Inspect all host and case spreads before anchor selection; this is not review approval."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("identity", "vector", "reference", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    result = compare(*(read_collection(getattr(args, n)) for n in ("identity", "vector", "reference")))
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
