"""Compare complete hosted reports without changing source or requesting jobs."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qualify import NEGATIVES, case_key, cases, geometric


def analyze(reports):
    if len(reports) < 2:
        raise ValueError("At least two hosted reports are needed for cross-host comparison")
    first = reports[0]
    target = first["target_speedup"]
    if not math.isfinite(target) or target <= 1:
        raise ValueError("Invalid recorded target")
    expected = {case_key(shape) for shape in cases() if shape[4]}
    if set(first.get("survey", {})) != expected:
        raise ValueError("The first host must supply the complete launch survey")
    hosts = []
    for report in reports:
        if (report["status"] != "completed" or not report.get("edge_cases_passed")
                or not report.get("kernel_edge_cases_passed")):
            raise ValueError("Incomplete/failed qualification cannot be accepted")
        if {row["name"] for row in report["controls"] if row.get("rejected")} != set(NEGATIVES):
            raise ValueError("Missing rejected negative controls")
        for key in ("runtime_sha256", "combined_source_sha256", "chosen_baseline", "confirmation_plans", "target_speedup"):
            if report[key] != first[key]:
                raise ValueError(f"Reports differ in {key}; compare the same implementation and plans")
        if set(report["confirmation"]) != expected:
            raise ValueError("Missing performance workloads")
        if "survey" in report:
            if set(report["survey"]) != expected:
                raise ValueError("Incomplete launch survey")
        elif not report.get("survey_reused_from_frozen_plans"):
            raise ValueError("Missing launch survey or frozen-plan confirmation marker")
        names = set(first["confirmation_plans"])
        repetitions = report["confirm_pairs"]
        if repetitions < 3:
            raise ValueError("Too few confirmation pairs")
        raw_ratios = {}
        for key, row in report["confirmation"].items():
            raw_ratios[key] = {}
            if set(row) != names:
                raise ValueError("Missing confirmed plan")
            for name, values in row.items():
                if len(values["pairs"]) != repetitions or len(values["ratios"]) != repetitions:
                    raise ValueError("Incomplete confirmation pairs")
                if any(not math.isfinite(r) or r <= 0 for r in values["ratios"]):
                    raise ValueError("Invalid timing ratio")
                computed = []
                for pair in values["pairs"]:
                    b, c = (pair["runs"][module]["seconds"] for module in ("0", "1"))
                    if not all(math.isfinite(value) and value > 0 for value in (b, c)):
                        raise ValueError("Invalid raw timing")
                    computed.append(b / c)
                if any(not math.isclose(a, b, rel_tol=1e-12) for a, b in zip(computed, values["ratios"])):
                    raise ValueError("Stored ratios disagree with raw timing")
                raw_ratios[key][name] = computed
        # Recompute aggregates from raw pairs instead of trusting summary fields.
        speedups = {name: geometric(statistics.median(row[name])
                                    for row in raw_ratios.values()) for name in names}
        identity_pairs = [geometric(row["identity"][i] for row in raw_ratios.values())
                          for i in range(repetitions)]
        noise = max(abs(r - 1) for r in identity_pairs)
        remaining = speedups["optimized_combo"] / speedups["simple_combo"] - 1
        first_placement = next(iter(report["placement"].values()))
        observed_class = {"logical_cpus": sum(line.startswith("processor") for line in report["node"]["cpu"].splitlines()),
                          "numa_nodes": report["node"]["numa_nodes"],
                          "cpu_model": sorted({line.split(':', 1)[1].strip() for line in report["node"]["cpu"].splitlines()
                                               if line.startswith("model name")}),
                          "gpu_model": first_placement.get("device", "unavailable"),
                          "max_link_speed": first_placement.get("placement", {}).get("pcie_max_link_speed", ""),
                          "max_link_width": first_placement.get("placement", {}).get("pcie_max_link_width", "")}
        hosts.append({"observed_host_class": observed_class, "speedups": speedups,
                      "identity_pair_geomeans": identity_pairs, "observed_identity_noise": noise,
                      "gain_over_simple_combo": remaining,
                      "gain_exceeds_10x_observed_noise": remaining > 10 * noise,
                      "baseline_gain_exceeds_10x_observed_noise": speedups["optimized_combo"] - 1 > 10 * noise,
                      "initial_target_attained": speedups["optimized_combo"] >= target,
                      "contiguous_copy": report["contiguous_copy"]})
    fingerprints = {json.dumps(h["observed_host_class"], sort_keys=True) for h in hosts}
    if len(fingerprints) < 2:
        raise ValueError("Reports do not demonstrate two distinct observed host classes")
    return {"status": "evidence_complete", "hosts": hosts, "target_speedup": target,
            "chosen_baseline": first["chosen_baseline"],
            "headroom_demonstrated": all(h["gain_exceeds_10x_observed_noise"] and
                                         h["baseline_gain_exceeds_10x_observed_noise"] for h in hosts),
            "criterion_note": "Author safeguard, not a project acceptance rule or confidence bound. "
                              "The initial numeric target is provisional and reported separately. "
                              "Noise is the maximum observed deviation of confirmation pair geomeans. "
                              "Official baseline/calibration/reference checks are separate."}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("reports", nargs="+", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Refusing to overwrite existing analysis")
    try:
        result = analyze([json.loads(p.read_text()) for p in args.reports])
        result["inputs"] = [{"path": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in args.reports]
    except (ValueError, KeyError, TypeError) as exc:
        result = {"status": "incomplete_evidence", "error": str(exc)}
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result.get("headroom_demonstrated") else 3


if __name__ == "__main__":
    raise SystemExit(main())
