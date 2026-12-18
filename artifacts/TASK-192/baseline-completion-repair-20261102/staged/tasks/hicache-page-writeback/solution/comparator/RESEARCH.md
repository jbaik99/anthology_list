# Author research and implementation record

This records the original author experiments, outside the agent environment.
The `83679cd` hosted screen completed; follow-up implementation and validation
are described in [TRANSFER_RESEARCH.md](TRANSFER_RESEARCH.md). The screen's
new direct kernels did not establish the performance target.

Current follow-up candidates are in [DIRECT_METHODS.md](DIRECT_METHODS.md).
This document records earlier research; it is not a claim about current GPU performance.

## Starting evidence

The completed `eb39995` qualification on H100 (request 40684579177) measured
1.0240665x for the previous optimized combination against the globally tuned
32-block, 128-thread upstream baseline. The target remains 1.20x. The identity
control's largest aggregate pair deviation was 6.40%; the candidate's gain over
the simple combination was only about 1.026%. This is not convincing headroom evidence.
The largest contiguous D2H reference reached approximately 51.49 GB/s.

Earlier small-case IPC round trips were about 0.3 ms. The aebc122 ARM-handshake
PING diagnostic was 2.774 us; neither is the complete-call kernel latency.
The new CPU readiness protocol separates wakeup from request release. It never
moves CUDA launches, descriptor building, copies, synchronization, or response
delivery outside timing. Timers and references remain in the root supervisor;
the UVM admission guard and every-call full output checks remain required.

## Primary sources and decisions

1. [SGLang HiCache kernel at 5d8e90a](https://github.com/sgl-project/sglang/blob/5d8e90a0f96e6ba35603f9b27f2f1039268c810e/python/sglang/kernels/jit/csrc/kvcacheio/hicache.cuh)
   splits a logical copy worker into fewer than 32 lanes, uses vector packages,
   and explicitly issues K and V loads before stores. `subwarp.cuh` independently
   implements 8- and 16-lane token workers for this task's destination layout.
   It specializes row width and bounds each preload group to four vectors per
   lane. These standard techniques belong in the strong simple comparator if
   successful; adopting a newer library algorithm alone is not proof of sustained
   optimization headroom.
2. [LMCache memory kernels at 99cdd3e](https://github.com/LMCache/LMCache/blob/99cdd3ee2c7e9aad448b6fca2c956862bb7e63a2/csrc/cuda/mem_kernels.cu)
   explicitly schedule token, layer and K/V axes, with layout-dependent address
   calculations. Our additional source-striped candidates keep a layer pointer
   live across eight adjacent request tokens while preserving every mapping.
   They compare source locality against token-owned traversal at the same launch
   geometry and vector width. Benefit is a hypothesis, not a copied benchmark.
3. [NVIDIA nvbandwidth at 82fc4e8](https://github.com/NVIDIA/nvbandwidth/blob/82fc4e8c6afa0babb8687793678f615b3b8d793e/kernels.cu)
   uses multiple independent vector loads before streaming stores. This supports
   testing instruction-level parallelism, but its contiguous buffers differ from
   our indexed cross-layer copies. We use bounded preloads; its repeated-copy
   benchmark and sample-only verification are not imported into this evaluator.
4. [LMCache transfer paths at 99cdd3e](https://github.com/LMCache/LMCache/blob/99cdd3ee2c7e9aad448b6fca2c956862bb7e63a2/csrc/cuda/mp_mem_kernels.cu)
   include CUDA batch-copy paths. The aebc122 experiment permitted `copy_mode: "batch"` for
   staged plans; that extension has since been removed. In that experiment each chunk submitted its independent K/V descriptors together,
   following the gather event. One-slot and two-slot controls use identical
   kernels, chunks and launches with individual submissions for comparison.
   A successful library substitution must also enter the simple comparator.
5. [CUDA 12.8 Driver API](https://docs.nvidia.com/cuda/archive/12.8.1/cuda-driver-api/group__CUDA__MEM.html)
   requires independent copies within a batch, attributes covering all copies,
   and a non-legacy stream. The historical implementation used source access in stream order, one attribute
   range beginning at zero, and the existing copy stream. Destination pages are
   unique and K/V buffers disjoint. The fixed descriptor array accommodated the
   maximum 256 copies for a 128-page chunk. Host execution needs GPU validation;
   compiling against CUDA stubs does not validate driver behavior.
6. [CLO, Section 4](https://arxiv.org/html/2511.14510v1) combines CPU-light cache
   management, GDRCopy transfers and GPU-centric synchronization. Its approximate
   caching and sparse transfers do not meet this task's exact full-copy contract.
   Its principal transfer direction is host to device. We do not transfer its
   reported speedups or shared GPU-visible completion flags to this evaluator.
7. [NVIDIA CUDA Best Practices, zero copy](https://docs.nvidia.com/cuda/cuda-c-best-practices-guide/index.html#zero-copy)
   recommends coalesced, one-pass access to mapped pinned memory on discrete GPUs.
   The new kernels retain that property. Compression and repeated-destination
   reuse do not solve this opaque, fresh-content copy workload.

The new source is independently written; these links document design influences,
not code copied into the task. Existing SGLang adaptations retain their existing
Apache-2.0 attribution and licence.

## Bounded hosted comparison

`solution/qualification/research_probe.py` uses three fixed scattered workloads:
4 MiB, 128 MiB and 1 GiB. It compares the previous best geometry plan, four new
direct kernels and two request-order staged variants. The former batch variants have been removed. The previous plan is frozen in
`research-existing-plan.json`, copied from the completed `eb39995` report.

The 30-minute diagnostic budget includes admission, compilation, controls and
all candidate checks. Every geometry first runs actual baseline-versus-baseline
controls, with both execution orders. A median departure over 3%, or an
order-specific median departure over 5%, stops the candidate sweep and records
`timing_unstable`. These are author triage thresholds, not confidence intervals
or changes to the task's reward. Remaining budget is checked before each pair.

Each candidate has one checked warmup pair and four measured pairs, with two in
each order and the same input sequence across candidates. All outputs, sources,
unselected regions, indices and guards are checked by the production oracle.
The batch includes five negative controls and generic/empty/single/boundary
checks for all four new direct entrypoints. Maximum planned calls: 352. This
screen does not establish the 24-case geometric mean, a second-host result, or
the final target. It does not replace official baseline calibration.

On success, freeze worthwhile candidates and compare them against the strongest
simple implementation on every mapping mode with independent inputs. Measure
full-suite target attainment and remaining gains before starting agent rollouts.
On timing instability, budget exhaustion, or no improvement, retain the raw
evidence and report the specific failure; do not repeat the same full sweep.

The historical `HICACHE_AUTHOR_RESEARCH=1` setting selected this diagnostic
for `/run baseline environment=starter trials=1`. The pipeline's subsequent
starter validation is additional time; the 30-minute limit is not a limit on
the whole GitHub/Modal job. Neither the script nor local preparation dispatches
a remote run. Remove the temporary flag before official calibration.
