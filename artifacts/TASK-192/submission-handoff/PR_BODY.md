## Task

Implement TASK-192, `hicache-page-writeback`: optimize complete GPU-to-host KV-cache page write-back with layout conversion. The submission is CUDA device source, a bounded direct/staged execution plan and an experiment summary. It must preserve every BF16 storage bit, the source tensors and unselected destination regions.

This is a draft implementation for hosted baseline validation and implementation QA. Current-revision H100 execution, complete verifier qualification, sustained optimization headroom and target calibration are pending. Baseline metadata and the 1.20x target are explicitly provisional, not measured results.

## Why it matters for AI research

Offloading KV-cache pages frees GPU capacity but adds data movement and layout conversion. This task isolates that operation across small latency-sensitive and larger transfer-heavy workloads so that kernel mapping, copy efficiency and bounded overlap can be measured without a model-serving stack.

## What makes it hard

Direct mapped-host writes avoid a gather pass; staging adds GPU traffic and scheduling overhead but enables runtime-issued D2H copies. The better choice may vary with shape, page count and mapping. Submissions may change vectorization, work mapping, launch geometry, chunks and one-/two-slot scheduling within 256 MiB scratch.

These are optimization hypotheses. The upstream staged method already exists, and improving an untuned launch is insufficient evidence of sustained headroom. Global-launch qualification and comparison against strong simple direct/staged strategies remain required before claiming the task is ready for Check-in. If simple changes exhaust the measurable gains, the starter/workload needs revision with the reviewer.

## Baseline

The starter adapts SGLang's direct layer-first to page-first copy, preserving its warp traversal and 64-bit copy operations. `baseline.sh` copies the unchanged starter into `/workspace/submission`; `solve.sh` invokes it. Diagnostic author scripts are not called by these entrypoints.

Local validation of the current recovery revision:

- 32 CPU tests passed with no skips, covering fixture poisoning, full-output oracle behavior, plan bounds, mirrored evaluators, warm-up checks and failure/report classification.
- Local repository checks: 25 PASS, one advisory, zero blocking failures (checker checkout `9c9a1fa6`; current hosted checks still required).
- Actual bootstrap, CUDA worker library and guard-test source cross-compiled for Linux x86_64 using GCC 11.4. This is a source-build check on an ARM64 host, not native execution or a full Docker image build.
- CUDA 12.8.93 compiled baseline, staged, combined and negative-control modules to SM90 cubins; admission-probe PTX also assembled. No GPU execution was performed locally.

Historical platform probes are not official baseline statistics. Probe `225e8d47` passed a small smoke set on the previous implementation; `8158ea1b` exhausted its diagnostic time budget; `26ca10c0` stopped before kernel execution because its host enabled pageable access. None qualifies the new process-local UVM guard.

Next required evidence is the official `/run baseline environment=both trials=3` after automatic static/no-op checks. Baseline statistics in `task.toml` remain planned placeholders until that workflow succeeds.

## How it is verified and scored

The source-only candidate is compiled and executed as UID 2000. A separate CPU supervisor owns pristine inputs, the indexed-copy oracle and accepted wall-clock measurements. Before each warm-up and measured invocation, every selected destination word differs from its current answer; every invocation receives full destination/source/mapping/guard checks. Retained controls include no-copy, stale-answer skipping, page swaps, bit corruption and writes to unselected regions.

The CUDA worker starts through a bootstrap that installs an exact-driver UVM access guard before loading CUDA. It rejects ATS, mediates UVM initialization and rechecks per-FD pageable-access receipts. Before candidate execution, fresh workers must pass mapped-memory read/write and deny stack/heap/mmap reads and writes. This replaces the old blanket refusal based on device attribute 88. The current code still needs hosted qualification. Unsupported admission reports `environment_unsupported.json` without a reward; post-admission failures cannot request that retry.

Both evaluators use the same ABI, validity rules and metric. The protected evaluator has its own root-owned runtime, starter and disjoint input domain. There are 24 performance cases plus correctness edges. Complete-call time includes dispatch, launches, descriptor construction, copies and CPU-visible synchronization. Two fully checked warm-up pairs are excluded; five measured pairs produce each case's median speedup. Their equal-weight geometric mean is `S`. For a valid submission, reward is `clip((S - 1)/(S_target - 1), 0, 1)`. Invalid submissions receive zero; trusted/infrastructure failures leave no stale reward. Raw speedup, latency and bandwidth are reported separately.

Reviewer feedback addressed in source: fresh non-answer destinations for every timed call; full per-call checks and retained stale-answer negative control; separate timing/reference ownership with explicit HMM admission; and engineering-focused agent instructions. The originally requested generic no-cheat sentence is omitted because the current blocking `instruction-no-cheat` check explicitly prohibits it. The advisory eval-tell finding is the required result-file cleanup code, not instruction prose.

After Check-in approval, the target must be backed by valid calibration trajectories. The final four Grok rewards must have mean <=0.7 and population variance >0.02; failures must not be counted as valid zeros. A valid reward-1 reference and `/reference` evidence remain required before Final Sign-off.

## Resources

Each environment requests one H100 (`H100!`), 8 CPUs, 32 GiB host RAM and 40 GiB disk. Scratch is limited to 256 MiB. Agent and verifier images are separate CUDA 12.8.1 / Ubuntu 24.04 images with NumPy 2.2.6. Agent timeout is 43,200 seconds and verifier timeout 7,200 seconds. Rollout and verifier networks are disabled; setup uses the required allowlist. The HMM guard supports audited native Linux x86_64 driver variants and fails closed elsewhere.

## Sources and licences

- SGLang commit `efc9849520216b31b8a4a4322399e47e8dbde067`, Apache-2.0. Direct transfer and staged comparator adaptations, source paths and the licence are included under `environment/workspace/provenance/`.
- Process-local UVM guard adapted from Kartik's [Anthology PR #165](https://github.com/anthology-research/inference-optimization-1/pull/165). Exact original blob IDs, attribution and audit limitations are retained under `runtime/uvm_guard/` in both images.
- Exact NVIDIA open-module source revisions and driver-specific flag semantics are documented in `driver_adapter.h` and `PROVENANCE.md`. Proprietary 580.159.03 admission relies on the attributed upstream audit, not a new independent binary audit.
