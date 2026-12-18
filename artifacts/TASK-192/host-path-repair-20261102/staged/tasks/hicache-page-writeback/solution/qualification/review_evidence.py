"""Recompute both reward-signal Major checks from fixed, complete host reports.

Read-only author analysis. This neither changes the target nor dispatches work.
Bootstrap intervals describe within-host samples, not unseen-host guarantees.
"""
import argparse
import json
import math
from pathlib import Path
import re

import transfer_probe as probe


def analyze(reports):
    if len(reports) < 3:
        raise ValueError("At least three distinct GPU hosts are required")
    expected = {probe.q.case_key(shape) for shape in probe.PERFORMANCE}
    extra = {probe.q.case_key(shape) for shape in probe.PROPOSAL_EXTRA}
    required = ("identity", "vector_128", "reference_rows16")
    first = reports[0]
    target = first["target_speedup"]
    if not math.isfinite(target) or target <= 1:
        raise ValueError("Invalid target")
    uuids, hosts = set(), []
    for report in reports:
        if report["status"] != "recovery_comparison_complete":
            raise ValueError("Incomplete comparisons cannot qualify")
        for field in ("source_sha256", "runtime_sha256", "reference_sha256", "plans", "target_speedup"):
            if report.get(field) != first.get(field) or report.get(field) is None:
                raise ValueError(f"Reports differ in or lack {field}")
        match = re.search(r"GPU UUID\s*:\s*(GPU-[A-Za-z0-9-]+)", report["hardware"]["gpu"]["stdout"])
        if not match or match[1] in uuids:
            raise ValueError("Missing or repeated physical GPU UUID")
        uuids.add(match[1])
        if {c["name"] for c in report["controls"] if c.get("rejected")} != set(probe.q.NEGATIVES):
            raise ValueError("Missing rejected negative controls")
        if any(name in report["disqualified"] for name in required):
            raise ValueError("Identity, vector and submitted reference must all be valid")
        if not report["edges"] or not all(edge.get("correct") for edge in report["edges"]):
            raise ValueError("Missing or failed correctness edges")
        if set(report["proposal_extra"]) != extra:
            raise ValueError("Missing original-proposal diagnostics")
        for row in report["proposal_extra"].values():
            if any(len(row[name]["pairs"]) != 1 for name in required):
                raise ValueError("Missing checked original-proposal pair")
        phases = []
        for phase, count in (("recovery_initial", probe.RECOVERY_PAIRS),
                             ("recovery_confirmation", probe.CONFIRM_PAIRS)):
            records = report[phase]
            if set(records) != expected:
                raise ValueError("Every primary workload is required")
            for row in records.values():
                for name in required:
                    if len(row[name]["pairs"]) != count:
                        raise ValueError("Missing timed pairs")
                seeds = [[p["seed"] for p in row[name]["pairs"]] for name in required]
                if not all(values == seeds[0] for values in seeds):
                    raise ValueError("Controls did not receive the same fixtures")
            summary = {name: probe.summarize(records, name)["geomean"] for name in required}
            # Use order-balanced aggregate identity deviation, not individual
            # first/second ratios which intentionally contain order asymmetry.
            identity_reward = max(0., (summary["identity"] - 1.) / (target - 1.))
            identity_noise = abs(summary["identity"] - 1.)
            lower = probe.confidence_lower(records, "reference_rows16")
            vector_upper = probe.confidence_bounds(records, "vector_128")[1]
            relative_lower = probe.confidence_lower(records, "reference_rows16", relative_to="vector_128")
            phases.append({"phase": phase, "speedups": summary,
                           "identity_reward": identity_reward, "identity_deviation": identity_noise,
                           "reference_95_lower": lower, "vector_95_upper": vector_upper,
                           "reference_to_vector_95_lower": relative_lower})
        hosts.append({"gpu_uuid": match[1], "phases": phases})
    phases = [phase for host in hosts for phase in host["phases"]]
    noise = max(phase["identity_deviation"] for phase in phases)
    vector_upper = max(phase["vector_95_upper"] for phase in phases)
    reference_lower = min(phase["reference_95_lower"] for phase in phases)
    margin = max(10. * noise, .001)
    timing_ok = all(p["identity_reward"] < .01 for p in phases) and noise < .001
    headroom_ok = (vector_upper + margin < target <= reference_lower
                   and all(p["reference_to_vector_95_lower"] > 1. + margin for p in phases))
    return {"timing_major_pass": timing_ok, "headroom_major_pass": headroom_ok,
            "ready_for_official_validation": timing_ok and headroom_ok,
            "target_speedup": target, "hosts": hosts,
            "feasible_target_interval": {"exclusive_lower": vector_upper + margin,
                                         "inclusive_upper": reference_lower},
            "note": "Author evidence check, not reviewer approval or official validation. "
                    "Both official baseline splits and reference splits still need validation. "
                    "No target, workload or scoring files have been modified by this analysis."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        result = analyze([json.loads(path.read_text()) for path in args.reports])
    except (ValueError, KeyError, TypeError) as exc:
        result = {"ready_for_official_validation": False, "error": str(exc)}
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result["ready_for_official_validation"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
