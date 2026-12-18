# TASK-192 handoff

Local source and CPU verification are ready for review and an authorized commit.
No commit, push, comment or GPU job was performed. No ZIP/probe is required.

## Changes

- New page-fused reference, fixed 128x256 across every shape/mapping.
- No nested evaluation in reference.sh/run.py; pipeline owns evaluation.
- Starter, runtime, target 1.05 and all 43 validation cases unchanged.
- 100 CPU tests passed, including 152 model scenarios and 15 full-sized large
  cases. CUDA 12.8.93 SM90 compile: 34 registers, no spills or barriers.
- Static: 25 pass, 1 existing reward-visibility warning, 0 fail.

## Official sequence after an authorized commit/push

1. Wait for static and noop checks for that exact commit.
2. `/reference` evaluates the new candidate. The entrypoint does not spend an
   hour running other evaluations first. Inspect both splits, actual speedups,
   correctness, large cases and host link/placement. Prior results describe
   stream8/vector controls, not this new kernel.
3. The revised environment still needs `/run baseline environment=both trials=3`
   to replace provisional metadata. It measures the starter, not candidate gains.
4. Draft `/review` is advisory and may be used before Ready for Review. Human
   Check-in requires resolving substantive findings with evidence. An accepted
   reference run alone does not prove sustained headroom beyond simple methods.

The remaining empirical questions are new-kernel performance, improvement beyond
standard vectorization, and identity noise relative to the improvement. The
current local changes do not close those findings. No further automatic sweep
is installed to obtain that evidence implicitly.

See comparator/PAGE_FUSED.md for derivation and primary sources, verification.json
for checked source hashes, and COMMIT_MESSAGE.txt for the proposed commit message.
