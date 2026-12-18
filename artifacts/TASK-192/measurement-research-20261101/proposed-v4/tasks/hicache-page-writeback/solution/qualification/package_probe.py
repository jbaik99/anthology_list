"""Create a diagnostic ZIP without editing the normal task entrypoints."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import stat
import zipfile

TASK = Path(__file__).resolve().parents[2]
ROOT_ENTRIES = {"instruction.md", "task.toml", "environment", "solution", "tests"}
IGNORED = {"__pycache__", ".pytest_cache", ".ruff_cache", ".DS_Store"}


def package(task, destination, probe="smoke", qualification_budget=6600, direct_budget=4800):
    if type(qualification_budget) is not int or not 300 <= qualification_budget <= 7000:
        raise ValueError("Qualification budget must be an integer between 300 and 7000 seconds")
    if type(direct_budget) is not int or not 300 <= direct_budget <= 4800:
        raise ValueError("Direct-method budget must be an integer between 300 and 4800 seconds")
    entrypoint, arguments = {
        "smoke": ("probe.py", ""),
        "timing": ("timing_probe.py", ""),
        "timing-large-staged": ("timing_probe.py", " --case large --profile staged_warmed"),
        "recovery": ("recovery_probe.py", ""),
        "headroom": ("transfer_probe.py", f" --comparison recovery --budget-seconds {direct_budget}"),
        "qualification": ("qualify.py", f" --budget-seconds {qualification_budget}"),
        "direct-methods": ("transfer_probe.py", f" --budget-seconds {direct_budget}"),
    }[probe]
    if destination.exists() or destination.with_suffix(".manifest.json").exists():
        raise ValueError("Refusing to overwrite an existing package or manifest")
    if {p.name for p in task.iterdir()} != ROOT_ENTRIES:
        raise ValueError("Unexpected task-root entry; inspect before packaging")
    entries, manifest = [], {}
    for path in sorted(task.rglob("*")):
        relative = path.relative_to(task)
        if any(part in IGNORED for part in relative.parts):
            continue
        if path.is_symlink():
            raise ValueError(f"Symbolic link in task: {relative}")
        if path.is_dir():
            continue
        if not path.is_file() or path.stat().st_size > 100 * 1024 * 1024:
            raise ValueError(f"Unsupported file: {relative}")
        if any(part.startswith(".") or part in {"credentials", "id_rsa", "id_ed25519"}
               for part in relative.parts) or path.suffix in {".log", ".pyc", ".pyo", ".zip"}:
            raise ValueError(f"Unexpected generated or private file: {relative}")
        content = path.read_bytes()
        source_hash = hashlib.sha256(content).hexdigest()
        if relative.as_posix() == "solution/baseline.sh":
            content += (
                '\n# Diagnostic ZIP only: run the selected author probe after packaging the starter.\n'
                'script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"\n'
                f'exec /opt/venv/bin/python -I -u "$script_dir/qualification/{entrypoint}"{arguments}\n'
            ).encode()
        if relative.as_posix() == "solution/solve.sh":
            # The optional platform ZIP selects its diagnostic in baseline.sh.
            # The normal repository entrypoint remains baseline-only.
            content = ("#!/bin/bash\nset -euo pipefail\n"
                       'script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}\")" && pwd)"\n'
                       'exec bash "$script_dir/baseline.sh"\n').encode()
        info = zipfile.ZipInfo(f"{task.name}/{relative.as_posix()}")
        info.create_system = 3
        info.external_attr = (stat.S_IFREG | stat.S_IMODE(path.stat().st_mode)) << 16
        info.compress_type = zipfile.ZIP_DEFLATED
        entries.append((info, content))
        manifest[relative.as_posix()] = {"source_sha256": source_hash,
            "packaged_sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content)}
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for info, content in entries:
            archive.writestr(info, content)
    if destination.stat().st_size >= 256 * 1024 * 1024:
        raise ValueError("Package exceeds the platform upload limit")
    record = {"kind": "probe-only", "probe": probe, "arguments": arguments.strip(),
              "task": task.name, "source": str(task),
              "override": "baseline.sh appends the selected probe; solve.sh invokes only that entrypoint",
              "zip_sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
              "zip_bytes": destination.stat().st_size, "files": manifest}
    destination.with_suffix(".manifest.json").write_text(json.dumps(record, indent=2) + "\n")
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--probe", choices=("smoke", "timing", "timing-large-staged", "recovery", "headroom", "qualification", "direct-methods"), default="smoke")
    parser.add_argument("--qualification-budget-seconds", type=int, default=6600,
                        help="Author batch limit; fit within the available hosted duration")
    parser.add_argument("--direct-budget-seconds", type=int, default=4800,
                        help="Direct-method batch limit; 300..4800 seconds, including confirmation")
    args = parser.parse_args()
    result = package(TASK, args.output.resolve(), probe=args.probe,
                     qualification_budget=args.qualification_budget_seconds,
                     direct_budget=args.direct_budget_seconds)
    print(json.dumps({"zip": str(args.output.resolve()), "bytes": result["zip_bytes"],
                      "sha256": result["zip_sha256"], "files": len(result["files"])}, indent=2))


if __name__ == "__main__":
    main()
