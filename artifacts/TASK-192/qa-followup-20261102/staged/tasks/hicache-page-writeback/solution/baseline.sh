#!/bin/bash
set -euo pipefail
mkdir -p /workspace/submission
install -m 644 /workspace/starter/kernels.cu /workspace/submission/kernels.cu
install -m 644 /workspace/starter/plan.json /workspace/submission/plan.json
install -m 644 /workspace/starter/summary.md /workspace/submission/summary.md
