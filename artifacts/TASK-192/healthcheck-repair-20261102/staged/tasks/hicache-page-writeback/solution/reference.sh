#!/usr/bin/env bash
set -euo pipefail
task_solution_dir="$(dirname "$(realpath "$0")")"
exec /opt/venv/bin/python "$task_solution_dir/reference/run.py"
