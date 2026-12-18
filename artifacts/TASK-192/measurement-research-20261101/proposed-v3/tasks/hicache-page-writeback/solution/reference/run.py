"""Package the fixed candidate; the pipeline owns evaluation.

No nested validation, child processes, target updates or benchmark execution.
Control packaging helpers do not execute any control.
"""
from pathlib import Path
import json
import shutil
import sys

SOLUTION = Path(__file__).resolve().parents[1]


def package_rows(workspace, submission, solution=SOLUTION):
    submission.mkdir(parents=True, exist_ok=True)
    # Kernels and headers are task-owned files; no generated binaries are shipped.
    # Keep the upstream implementation and launch for transfer-heavy requests.
    # The plan chooses solely by public request size, never by timing or data.
    source = (workspace / "starter/kernels.cu").read_text()
    (submission / "kernels.cu").write_text(
        source + '\n#include "row_copy.cuh"\n')
    shutil.copy2(solution / "comparator/subwarp.cuh", submission / "subwarp.cuh")
    shutil.copy2(solution / "reference/row_copy.cuh", submission / "row_copy.cuh")
    for original, name in (("row_plan.json", "plan.json"), ("row_summary.md", "summary.md")):
        shutil.copy2(solution / "reference" / original, submission / name)


def package(workspace, submission, solution=SOLUTION):
    """Package the single committed reference, without running any experiment."""
    profile = json.loads((solution / "reference/profile.json").read_text())["profile"]
    if profile == "row_owned":
        package_rows(workspace, submission, solution)
    else:
        sys.path.insert(0, str(solution / "qualification"))
        from fixed_profiles import package as package_fixed
        package_fixed(workspace, submission, solution, profile)
    return profile


def control_submissions(workspace, output, solution=SOLUTION):
    starter = workspace / "starter"
    original = json.loads((starter / "plan.json").read_text())
    profiles = (("identity", original["default"]["blocks"], original["default"]["threads"], "writeback"),
                ("launch_128", 128, 128, "writeback"),
                ("vector_128", 128, 256, "direct_vector"),
                ("staged_2", 128, 256, "gather"))
    for name, blocks, threads, entry in profiles:
        directory = output / name / "submission"
        directory.mkdir(parents=True, exist_ok=True)
        source = (starter / "kernels.cu").read_text()
        if entry == "direct_vector":
            source += '\n#include "direct_vector.cuh"\n'
            shutil.copy2(solution / "comparator/direct_vector.cuh", directory / "direct_vector.cuh")
        if entry == "gather":
            source += "\n" + (solution / "comparator/kernels.cu").read_text()
        (directory / "kernels.cu").write_text(source)
        plan = {"version": 1, "rules": [], "default": {
            "form": "staged" if entry == "gather" else "direct", "entry": entry,
            "blocks": blocks, "threads": threads}}
        if entry == "gather":
            plan["default"].update(slots=2, chunk_bytes=128 << 20)
        (directory / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
        shutil.copy2(starter / "summary.md", directory / "summary.md")
        yield name, directory


def main(workspace=None):
    workspace = Path("/workspace") if workspace is None else Path(workspace)
    profile = package(workspace, workspace / "submission")
    print(f"REFERENCE_SUBMISSION {profile}; packaged for pipeline evaluation", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
