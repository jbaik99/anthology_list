#!/bin/bash
set -euo pipefail
# Full-run output from evaluate.py: /logs/verifier/reward.json
# {"reward": float, "invalid": int, "speedup": float, "latency_ms": float, "payload_gbps": float}
# --quick writes quick.json only; infrastructure failures leave no full result.
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
exec /opt/venv/bin/python -I /workspace/runtime/evaluate_entry.py "$@"
