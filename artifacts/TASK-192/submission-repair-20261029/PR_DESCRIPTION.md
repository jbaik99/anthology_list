## Task

TASK-192 optimizes complete GPU-to-host KV-cache page write-back and layer-to-page layout conversion. Agents deliver CUDA device source, a bounded direct/staged execution plan and an experiment summary. Outputs must preserve every BF16 storage bit, source tensors and unselected destination regions.

The current revision addresses two findings from reference collection [40869994413](https://github.com/anthology-research/inference-optimization-1/actions/runs/40869994413): trial 1 rejected an unaudited proprietary 610.43.02 driver before execution, and the page-fused candidate regressed on large transfers. It admits that exact proprietary source family after checking NVIDIA's official package and access-control ABI; all device memory isolation probes remain required. The reference retains the measured page-fused path for one through four pages and uses the unchanged upstream kernel and launch for larger or empty requests. No timed control sweep runs inside the reference entrypoint.

## Why it matters for AI research

KV-cache offload frees GPU capacity but adds data movement and layout conversion. This task isolates that operation so that vectorization, parallel work assignment and bounded staging can be measured without a model-serving stack.

## What makes it hard

The direct path combines strided source reads with page-contiguous mapped-host writes. Staging enables runtime-issued D2H copies but adds GPU traffic and scheduling costs. Small requests can expose address-generation and work-distribution overhead; large requests can approach the host-transfer limit.

The original large-heavy aggregate did not demonstrate the proposed 20% headroom. The current primary workload is explicitly revised to the full Cartesian product L={16,64}, D={256,1024}, pages={1,4}, across contiguous, permuted and scattered mappings (24 cases). All 15 original large cases remain fully checked and timed, reported separately. This scope change requires review. The initial target is 1.05x and remains subject to post-Check-in calibration. Lowering the target does not itself prove sustained headroom.

## Baseline

The starter preserves SGLang's source kernel and uses the measured global 32-block, 128-thread launch. `solve.sh` calls `baseline.sh`; neither runs author experiments. Current-scope baseline metadata remains explicitly provisional, pending `/run baseline environment=both trials=3`. Earlier statistics measured a different workload and must not be reused.

The page-fused source at 352241a1 produced the following hosted results. These are reference results, not baseline statistics, and are not measurements of the newly packaged fallback plan.

| Trial / split | Primary speedup | Reward | Large speedup | Invalid |
|---|---:|---:|---:|---:|
| 1 / validation and test | missing | missing | missing | not evaluated |
| 2 / validation | 1.059552421 | 1.000000000 | 0.985798738 | 0 |
| 2 / test | 1.046892923 | 0.937858453 | 0.956921513 | 0 |
| 3 / validation | 1.063267994 | 1.000000000 | 0.939415775 | 0 |
| 3 / test | 1.061050460 | 1.000000000 | 0.926862163 | 0 |

Each completed evaluation checked all 43 cases. The workflow failed because trial 1 was unsupported before execution. Both test splits regressed on all 15 large cases, motivating the upstream fallback. Missing results are not counted as zeros or successes. See `solution/REFERENCE_RESULTS.md` for provenance, exact hashes and repair boundaries.

Local verification of the repair:

- All 101 CPU checks passed, including source-level copy-oracle checks, all 15 full-sized large cases, packaging/dispatch and exact driver-banner/flag tests for both runtimes.
- CUDA 12.8.93 compiled both entries to SM90 without spills or barriers. The page-fused machine code matches the prior local build byte for byte; the fallback machine code matches a fresh standalone starter build. This does not guarantee identical GPU timing.
- Repository static checks: 25 pass, one existing reward-visibility advisory, zero failures. Whitespace checks pass against both HEAD and the PR merge base.
- The revised package still requires hosted admission and performance evaluation. No local GPU run is claimed.

## How it is verified and scored

A separate CPU supervisor owns pristine inputs, the indexed-copy oracle and accepted wall-clock timing. Every warm-up and timed invocation starts from non-answer destination contents and receives complete output/source/mapping/guard checks. No-copy and stale-answer controls remain. Candidate device code executes in a worker protected by the process-local UVM guard; mapped-memory access must work while stack/heap/mmap reads and writes must be denied.

Each full evaluation includes 24 primary cases, 15 separately reported large cases and four correctness edges. Two checked warm-up pairs are excluded; six checked timed pairs balance baseline/candidate order. The primary measure S is the geometric mean of the primary cases' median paired speedups. Valid reward is `clip((S - 1)/(1.05 - 1), 0, 1)`; incorrect submissions receive zero. Infrastructure/admission failures do not create successful rewards. Raw speedup, latency, bandwidth, placement and large-case regressions remain visible.

The original review's fresh-destination, HMM isolation, instruction wording, quick-mode contract and metadata-attribution repairs remain. Sustained gains beyond simple vectorization and sufficiently low identity noise are not yet established by the current measurements; those findings are not marked closed. Incomplete simple-vector controls on different hosts reached 1.0529x and 1.0815x and cannot establish a same-host comparison. Required reward-file visibility is documented for reviewer consideration. This PR remains Draft while full baseline and implementation QA are completed; post-Check-in calibration and agent trials are separate stages.

## Resources

Each environment requests one H100 (`H100!`), 8 CPUs, 32 GiB host RAM and 40 GiB disk. Staging scratch is limited to 256 MiB. Agent and verifier images use CUDA 12.8.1 / Ubuntu 24.04 and NumPy 2.2.6. Agent timeout is 43,200 seconds and verifier timeout 7,200 seconds. Rollout and verifier networks are disabled; setup uses the required allowlist. GPU isolation remains restricted to audited native Linux x86_64 driver variants.

## Sources and licences

- SGLang commit `efc9849520216b31b8a4a4322399e47e8dbde067`, Apache-2.0; source attribution and licence are under `environment/workspace/provenance/`.
- Process-local UVM guard adapted from Kartik's [PR #165](https://github.com/anthology-research/inference-optimization-1/pull/165); original Git blob IDs and changes are retained in both `runtime/uvm_guard/PROVENANCE.md` copies.
- NVIDIA open-module commits and exact proprietary package SHA-256 values are recorded in `driver_adapter.h` and `UPSTREAM_AUDIT.md`. Proprietary 610.43.02 was independently checked against NVIDIA's official package and its pinned open counterpart; this is source compatibility evidence, not attestation of an installed binary.
- NVIDIA vectorized-access/grid-stride guidance, CUDA Best Practices and CUTLASS arithmetic examples motivate the page-fused method; links and derivation are in `solution/comparator/PAGE_FUSED.md`. No CUTLASS code or dependency is imported.
