## Task and current change

TASK-192 optimizes complete GPU-to-host KV-cache page write-back with exact BF16 storage preservation. The previous reference wrapper ran four full control evaluations before submission evaluation; all three wrappers exhausted their 3600-second budget, and two subsequent evaluations were blocked by the existing validation lock. The reference entrypoint now only packages device source and configuration, leaving evaluation to the pipeline.

The new fixed reference kernel shares page mappings and K/V address work, and hoists layer-pointer lookup and row decoding when the destination stride preserves layer/column coordinates. One 128x256 launch covers all geometries. The source includes a general decoder for other shapes. The mathematical derivation and external sources are in solution/comparator/PAGE_FUSED.md.

## Scope and measurement

The current primary suite is the complete product L={16,64}, D={256,1024}, pages={1,4}, with three mappings: 24 cases. All 15 original large-transfer cases remain fully timed and checked, reported separately. This is a disclosed revision of the original workload, not a re-scoring of historical results. The target is 1.05x, pending qualification and required post-Check-in calibration. Measurements use two checked warm-up pairs and six checked timed pairs with balanced order, fresh non-answer destinations and full correctness checks. First-touch-before-registration allocation and HMM admission remain in place. The latest kernel/entrypoint changes do not change the starter, runtime, target or case matrix.

## Evidence

- 100 CPU tests passed: the existing 99-test suite plus the full-sized large-kernel test. Actual source indexing is checked in 152 scenarios and all 15 full-sized large regression cases.
- CUDA 12.8.93 compiled the reference to SM90 PTX/cubin: 34 registers, zero spills and barriers; no external device symbols or module-level device storage. The invariant PTX loops retain vector loads/stores without repeated metadata loads or division.
- Static checks: 25 pass, one existing reward-visibility advisory, zero failures. Patch whitespace check passes.
- No GPU result exists for this new page-fused source. The previous stream8 candidate completed validation 2 at 1.009980x, invalid=0, on PCIe 16 GT/s x16; its official job failed because of the wrapper. The standard vector control reached 1.052892x and 1.081483x over the primary cases on two PCIe 32 GT/s x16 hosts, but did not complete the full evaluation. These are different-host observations, not a direct comparison or a result for the new kernel.

## Review disposition

The strong 32x128 upstream starter, device-only optimization interface, fresh-destination checks, HMM isolation, precise quick-mode contract and neutral instruction wording are preserved. Official baseline metadata remains provisional for the revised environment. Sustained headroom beyond simple vectorization and noise relative to achievable gains still need measured evidence; smaller compiled code and CPU correctness do not close these findings. The reward-file visibility exception is documented for reviewer consideration.

This remains a Draft implementation. A successful implementation QA result and the required evidence precede Ready for Review for human Check-in; post-Check-in calibration and agent trials are separate stages.
