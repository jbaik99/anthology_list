"""Read retained official results; never launch or modify an evaluation."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import statistics
import zipfile


def geometric(values):
    values = list(values)
    return math.exp(statistics.mean(map(math.log, values))) if values else None


def inspect(archive, expected, kind):
    expected_shapes = ((16, 256, 4), (16, 1024, 4), (32, 256, 8),
                       (32, 1024, 16), (64, 512, 16), (16, 2048, 64),
                       (64, 1024, 32), (64, 1024, 64))
    expected_cases = {(l, d, p, m) for l, d, p in expected_shapes
                      for m in ("contiguous", "permuted", "scattered")}
    rows = {}
    with zipfile.ZipFile(archive) as source:
        for name in source.namelist():
            if not name.endswith("/verifier/details.json"):
                continue
            match = re.search(r"(?:^|/)run-(\d+)/harbor-(primary|test)-output/", name)
            if not match:
                continue
            trial = int(match[1])
            split = "validation" if match[2] == "primary" else "test"
            data = json.loads(source.read(name))
            result = data.get("result", {})
            cases = [c for c in data.get("cases", []) if c.get("scored")]
            case_keys = {(c["L"], c["D"], c["pages"], c["mapping"]) for c in cases}
            controls = data.get("stability_controls", [])
            links = [p.get("pcie_link", {}) for p in data.get("memory_admission", [])]
            speedup = result.get("speedup")
            finite = isinstance(speedup, (float, int)) and math.isfinite(speedup) and speedup > 0
            fingerprint = (expected["submission_sha256"] if kind == "reference"
                           else expected["baseline_sha256"])
            checks = {
                "invalid_zero": result.get("invalid") == 0,
                "finite_speedup": finite,
                "original_24_cases": len(cases) == 24 and case_keys == expected_cases,
                "baseline_hash": data.get("baseline_sha256") == expected["baseline_sha256"],
                "submission_hash": data.get("submission_sha256") == fingerprint,
                "protocol_hash": data.get("timing_protocol", {}).get("sha256")
                    == expected["timing_protocols"][split],
                "fourteen_controls": len(controls) == 14,
                "controls_pass": bool(controls) and all(c.get("summary", {}).get("passed") is True
                                                       for c in controls),
                "aggregate_control_pass": data.get("stability_summary", {}).get("passed") is True,
                "representative": data.get("timing_representative") is True,
                "gen5_x16": bool(links) and all(p.get("speed") == "32.0 GT/s PCIe"
                                                and p.get("width") == "16" for p in links),
            }
            if cases and all(isinstance(c.get("speedup"), (float, int)) and c["speedup"] > 0
                             for c in cases):
                computed = geometric(c["speedup"] for c in cases)
                checks["aggregate_matches_equal_weights"] = finite and math.isclose(
                    computed, speedup, rel_tol=1e-12, abs_tol=1e-12)
            else:
                checks["aggregate_matches_equal_weights"] = False
            large = [c for c in cases if c.get("payload_bytes", 0) >= 128 << 20]
            small = [c for c in cases if c.get("payload_bytes", 0) < 128 << 20]
            checks["large_case_count"] = len(large) == 15
            per_case = [{k: c.get(k) for k in ("L", "D", "pages", "mapping", "speedup",
                                              "candidate_seconds", "payload_bytes")} for c in cases]
            rows[trial, split] = {
                "trial": trial, "split": split, "status": data.get("status"),
                "result": result, "checks": checks, "all_checks_pass": all(checks.values()),
                "source": name, "submission_sha256": data.get("submission_sha256"),
                "timing_protocol_sha256": data.get("timing_protocol", {}).get("sha256"),
                "links": links,
                "small_geometric_speedup": geometric(c["speedup"] for c in small)
                    if small and all(c.get("speedup", 0) > 0 for c in small) else None,
                "large_geometric_speedup": geometric(c["speedup"] for c in large)
                    if large and all(c.get("speedup", 0) > 0 for c in large) else None,
                "regressions": [c for c in per_case if c.get("speedup", 0) < 1],
                "cases": per_case,
            }
        for trial in (1, 2, 3):
            for split in ("validation", "test"):
                if (trial, split) not in rows:
                    rows[trial, split] = {"trial": trial, "split": split,
                                          "status": "missing", "all_checks_pass": False}
        diagnostics = []
        for name in source.namelist():
            if name.endswith(("environment_unsupported.json", "measurement_unstable.json", "/exception.txt")):
                diagnostics.append({"path": name, "text": source.read(name).decode("utf-8", "replace")[:2000]})
    ordered = [rows[k] for k in sorted(rows)]
    return {"archive_sha256": hashlib.sha256(Path(archive).read_bytes()).hexdigest(),
            "kind": kind, "expected_head": expected["head"],
            "all_six_normal": len(ordered) == 6 and all(r["all_checks_pass"] for r in ordered),
            "rows": ordered, "diagnostics": diagnostics}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--kind", choices=("reference", "baseline"), required=True)
    parser.add_argument("--expected", type=Path, default=Path(__file__).with_name("expected-run-fingerprints.json"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = inspect(args.archive, json.loads(args.expected.read_text()), args.kind)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"all_six_normal": report["all_six_normal"], "rows": [
        {k: r.get(k) for k in ("trial", "split", "status", "result", "all_checks_pass",
                               "small_geometric_speedup", "large_geometric_speedup")}
        for r in report["rows"]]}, indent=2))
