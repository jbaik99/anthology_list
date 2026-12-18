"""Strict, bounded device-source and execution-plan contract (stdlib only)."""
from __future__ import annotations

import json
import re
import stat
from pathlib import Path


class InvalidSubmission(Exception):
    pass


def object_without_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidSubmission(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def integer(value, low, high, name):
    if type(value) is not int or not low <= value <= high:
        raise InvalidSubmission(f"{name} must be an integer in [{low}, {high}]")
    return value


def validate_execution(value):
    if not isinstance(value, dict):
        raise InvalidSubmission("Execution rule must be an object")
    common = {"form", "entry", "blocks", "threads"}
    form = value.get("form")
    if form not in ("direct", "staged"):
        raise InvalidSubmission("form must be direct or staged")
    required = common | ({"slots"} if form == "staged" else set())
    optional = {"chunk_pages", "chunk_bytes"} if form == "staged" else set()
    if not required <= set(value) or not set(value) <= required | optional:
        raise InvalidSubmission(f"Execution requires {sorted(required)}; optional {sorted(optional)}")
    if not isinstance(value["entry"], str) or not re.fullmatch(r"[A-Za-z_]\w{0,63}", value["entry"], re.ASCII):
        raise InvalidSubmission("entry must be a bounded C identifier")
    integer(value["blocks"], 1, 65535, "blocks")
    threads = integer(value["threads"], 32, 1024, "threads")
    if threads % 32:
        raise InvalidSubmission("threads must be a multiple of 32")
    if form == "staged":
        if ("chunk_pages" in value) == ("chunk_bytes" in value):
            raise InvalidSubmission("Specify exactly one of chunk_pages and chunk_bytes")
        if "chunk_pages" in value:
            integer(value["chunk_pages"], 1, 128, "chunk_pages")
        else:
            integer(value["chunk_bytes"], 1 << 20, 256 << 20, "chunk_bytes")
        integer(value["slots"], 1, 2, "slots")
    return value


def validate_plan(plan):
    if not isinstance(plan, dict) or set(plan) != {"version", "default", "rules"}:
        raise InvalidSubmission("Plan requires exactly version, default, rules")
    if type(plan["version"]) is not int or plan["version"] != 1:
        raise InvalidSubmission("Unsupported plan version")
    validate_execution(plan["default"])
    if not isinstance(plan["rules"], list) or len(plan["rules"]) > 64:
        raise InvalidSubmission("rules must be a list of at most 64 rules")
    for rule in plan["rules"]:
        if not isinstance(rule, dict) or set(rule) != {"when", "execute"}:
            raise InvalidSubmission("Each rule requires exactly when and execute")
        when = rule["when"]
        if not isinstance(when, dict) or not when or not set(when) <= {"L", "D", "pages"}:
            raise InvalidSubmission("when must match one or more of L, D, pages")
        for key, value in when.items():
            integer(value, 0 if key == "pages" else 1,
                    {"L": 64, "D": 2048, "pages": 128}[key], key)
        validate_execution(rule["execute"])
    return plan


def select(plan, layers, width, pages):
    geometry = {"L": layers, "D": width, "pages": pages}
    choice = plan["default"]
    for rule in plan["rules"]:
        if all(geometry[key] == value for key, value in rule["when"].items()):
            choice = rule["execute"]
            break
    if choice["form"] == "staged":
        if "chunk_bytes" in choice:
            choice = dict(choice)
            budget = min(choice.pop("chunk_bytes"), (256 << 20) // choice["slots"])
            per_page = 2 * 64 * layers * width * 2
            choice["chunk_pages"] = max(1, min(pages or 1, budget // per_page))
        needed = 2 * choice["slots"] * choice["chunk_pages"] * 64 * layers * width * 2
        if needed > 256 * 1024 * 1024:
            raise InvalidSubmission("Selected staging plan exceeds 256 MiB scratch")
    return choice


def read_submission(path: Path):
    if not path.is_dir() or path.is_symlink():
        raise InvalidSubmission("Submission must be a real directory")
    files = {}
    total = 0
    for item in path.iterdir():
        compiled = item.name == "kernels.cu" or bool(
            re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}\.cuh", item.name))
        if not compiled and item.name != "plan.json":
            # Notes, experiments and other files are not compiler inputs.
            continue
        info = item.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise InvalidSubmission("Compiler inputs and plan.json must be regular, unlinked files")
        if item.name == "writeback_abi.cuh":
            raise InvalidSubmission("The supplied writeback_abi.cuh cannot be replaced")
        if compiled:
            total += info.st_size
        if info.st_size > 1024 * 1024 or total > 4 * 1024 * 1024 or len(files) >= 34:
            raise InvalidSubmission("Submission exceeds source size/file count limits")
        try:
            files[item.name] = item.read_text(encoding="utf-8")
        except UnicodeError as exc:
            raise InvalidSubmission("Sources must be UTF-8 text") from exc
    if not {"kernels.cu", "plan.json"} <= files.keys():
        raise InvalidSubmission("Missing kernels.cu or plan.json")
    if not files["kernels.cu"].strip():
        raise InvalidSubmission("kernels.cu is empty")
    try:
        plan = json.loads(files["plan.json"], object_pairs_hook=object_without_duplicates)
    except (ValueError, RecursionError) as exc:
        raise InvalidSubmission("Malformed plan JSON") from exc
    return files, validate_plan(plan)


def summary_diagnostics(path: Path):
    """Documentation feedback is advisory and never changes kernel acceptance."""
    note = path / "summary.md"
    try:
        info = note.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > 1024 * 1024:
            return {"summary_present": True, "summary_readable": False}
        content = note.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return {"summary_present": note.exists(), "summary_readable": False}
    headings = {line.strip().rstrip(":").casefold() for line in content.splitlines()}
    return {"summary_present": True, "summary_readable": True,
            "summary_headings_ok": {"## experiments", "## submitted solution"} <= headings}
