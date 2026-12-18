"""Offline workload estimate from an existing hosted survey; never dispatches."""
import argparse
import json
import math
from pathlib import Path
import statistics
from qualify import cases, case_key, execution_groups, profiles


def estimate(report):
    by_geometry = {}
    by_case = {}
    for key, rows in report["survey"].items():
        samples = []
        for row in rows.values():
            if row.get("same_execution_as"):
                continue
            for pair in row["pairs"]:
                samples.append(sum(run["seconds"] + run["prepare_seconds"] + run["inspect_seconds"]
                                   for run in pair["runs"].values()))
        if samples:
            by_case[key] = samples
            by_geometry.setdefault(tuple(key.split("/")[:2]), []).extend(samples)
    estimates = {}
    substitutions = []
    for label in ("median", "p95"):
        survey = confirmation = edges = 0
        pairs = 0
        for shape in cases():
            l, d, p, mode, measured = shape
            key = case_key(shape)
            samples = by_case.get(key)
            if not samples:
                samples = by_geometry[(str(l), str(d))]
                if label == "median":
                    substitutions.append(key)
            cost = (statistics.median(samples) if label == "median" else
                    sorted(samples)[math.ceil(0.95 * len(samples)) - 1])
            if measured:
                unique = len(execution_groups(profiles(), shape))
                survey += unique * cost  # one screening pair
                confirmation += 7 * 7 * cost  # 7 plans, 2 warmups + 5 pairs; no alias savings assumed
                pairs += unique + 49
            else:
                edges += 15 * cost  # 7 confirmation plans + 8 kernel edge profiles
        estimates[label] = {"survey_seconds": survey, "confirmation_seconds": confirmation,
                            "edge_seconds": edges, "paired_calls": pairs + 60,
                            "other_overhead_allowance_seconds": 600,
                            "qualification_seconds": survey + confirmation + edges + 600}
    return {"estimates": estimates, "substituted_cases": substitutions,
            "assumptions": ["Uses old hosted costs; no credit for faster CPU comparison.",
                "Confirmation assumes all seven plans differ (conservative for deduplication).",
                "Missing/edge cases use the same L/D pool geometry's measured costs.",
                "Adds 600 seconds for compilation, controls, fixture/reference creation, link tests and bookkeeping.",
                "These are projections, not guarantees or statistical runtime bounds.",
                "Subsequent baseline validation and image setup are separate from this estimate."]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    print(json.dumps(estimate(json.loads(args.report.read_text())), indent=2))
