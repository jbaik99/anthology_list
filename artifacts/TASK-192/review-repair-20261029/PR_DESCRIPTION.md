## Task and revision

TASK-192 optimizes exact GPU-to-host KV-cache page write-back with layout
conversion. Previous measurements did not establish sustained headroom over
the tuned starter: most large cases already reached about 50–52 GB/s, and
identity measurements varied materially on some hosts.

This revision changes the primary workload to the complete Cartesian product
L={16,64}, D={256,1024}, pages={1,4}, each with contiguous, permuted and scattered
mappings (24 cases, 1–64 MiB). It retains all 15 original large-transfer cases
as separately timed, fully checked regression diagnostics. This is a material
revision of the approved workload and aggregate, not a claim of improvement on
the original suite. The initial target changes from 1.20 to 1.05; it has not yet
been attained in a hosted run of this revision.

## Measurement and execution

Host pools now use anonymous CPU mappings, explicit first touch on the worker's
GPU-local CPU affinity, then CUDA registration. The mapped-memory admission
probe exercises the same allocator. Denied NUMA binding/query operations are
still reported; locality and noise reduction are not assumed. Six timed pairs
balance execution order. Fresh non-answer destinations, full checks on every
call, independent CPU timing/references and HMM isolation are retained.

The new solution/reference.sh packages one fixed page-owned streaming kernel
with a global 32x128 plan. Before pipeline evaluation it saves full public
identity, launch-only, vectorized and staged control results under
/logs/agent/reference-controls/. Controls have a combined 3600-second budget;
timeout or invalid controls fail explicitly and retain evidence. No plan or
target is selected from their results. The official /reference command runs
three submissions with public validation and hidden replay. Ordinary solve.sh
continues to call baseline.sh only.

## Evidence and pending review

CPU regression suite: 97 passed. Four reference-packaging/workflow tests also
passed (two overlap that suite, two are additional). The actual trusted worker
compiled natively on ARM with warnings treated as errors. All five packaged
candidate/control CUDA modules compiled to SM90 PTX and cubin. Static checks:
25 PASS, one documented reward-writer visibility advisory, zero failures.
Patch whitespace checks passed. These are source/CPU checks, not GPU timings.

The previous successful baseline was measured at 0d6a3aa, collected in
40831675711 on 2026-10-29, and written back by bot commit 3a28fb1. It does not
apply to this material revision; metadata is explicitly provisional again.

Headroom beyond simple controls, target attainment, large-transfer behavior
and measurement stability remain to be established by hosted evidence. The
Major finding is not marked resolved merely because the workload and target
changed. Draft /reference is available after passing static/no-op checks; use
its results before spending the new baseline run. Then rerun advisory /review
with the evidence before human Check-in. See solution/REVIEW_REPAIR.md for
exact changes, prior evidence boundaries and commands.
