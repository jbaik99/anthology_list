## Experiments

Record the approaches you try, their complete-call latency and the commands
used to reproduce your measurements.

## Submitted solution

The kernel traverses mapped tokens by warp, then layers, and copies each K/V
row with 64-bit loads and stores. Copy this directory's three submission files
to `/workspace/submission/` and run `/workspace/validation/val.sh`.
