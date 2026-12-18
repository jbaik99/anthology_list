"""Package frozen submissions for the official reference path; never evaluate.

To measure a control, set reference/profile.json to its name before committing.
Every /reference then runs precisely one declared submission on three attempts.
No dispatch flag, evaluator identity, host condition, or timing selects a profile.
"""
import json
from pathlib import Path
import shutil

PROFILES = ("row_owned", "identity", "vector_128", "tma_rows")


def package(workspace, submission, solution, profile):
    if profile not in PROFILES:
        raise ValueError(f"Unknown fixed profile: {profile}")
    if profile == "row_owned":
        raise ValueError("The measured row-owned packager owns this profile")
    submission.mkdir(parents=True, exist_ok=True)
    # Remove only stale compiler inputs in the destination submission directory.
    # Sources are copied afresh, never edited by the timing process.
    for path in submission.iterdir():
        if path.is_file() and (path.suffix == ".cuh" or path.name in ("kernels.cu", "plan.json")):
            path.unlink()
    source = (workspace / "starter/kernels.cu").read_text()
    plan = json.loads((workspace / "starter/plan.json").read_text())
    if profile != "identity":
        header, entry, blocks, threads = (
            ("direct_vector.cuh", "direct_vector", 128, 256) if profile == "vector_128" else
            ("tma_rows.cuh", "direct_tma_rows", 64, 128))
        source_directory = "comparator" if profile == "vector_128" else "reference"
        shutil.copy2(solution / source_directory / header, submission / header)
        if profile == "tma_rows":
            shutil.copy2(solution / "reference/cooperative_rows.cuh", submission / "cooperative_rows.cuh")
            shutil.copy2(solution / "reference/private_rows.cuh", submission / "private_rows.cuh")
        source += f'\n#include "{header}"\n'
        if profile == "tma_rows":
            source += '\n#include "private_rows.cuh"\n'
        execution = {"form": "direct", "entry": entry, "blocks": blocks, "threads": threads}
        # A fixed public interval includes all three small proposal geometries,
        # including eight-page requests. Every intermediate size is supported.
        plan["rules"] = [{"when": {"pages": p}, "execute": execution} for p in range(1, 9)]
        if profile == "vector_128":
            # Measure simple vectorization on the full matrix. An unmeasured
            # fallback must not make the advanced implementation look better.
            plan["default"] = dict(execution)
        if profile == "tma_rows":
            # One committed submission, with a static input-width rule. No
            # measurement, mapping, host identity or profile switch chooses it.
            plan["default"] = dict(execution, entry="direct_private_rows", blocks=256)
            plan["rules"] = [{"when": {"D": 2048},
                              "execute": dict(execution, blocks=256)}]
            fixed = json.loads((solution / "reference/plan.json").read_text())
            if plan != fixed:
                raise ValueError("The committed private/bulk recipe differs from the reference plan")
    (submission / "kernels.cu").write_text(source)
    (submission / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    if profile == "tma_rows":
        shutil.copy2(solution / "reference/summary.md", submission / "summary.md")
    else:
        (submission / "summary.md").write_text(
            "## Submitted solution\n\nFixed author control: " + profile +
            ". No performance result is implied by packaging.\n\n## Experiments\n\n"
            "The official pipeline measures this frozen source and plan.\n")
