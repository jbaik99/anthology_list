# Cooperative host-row pipeline

The active `direct_tma_rows` entry keeps its ABI name for packaging compatibility.
It now gathers into two 16 KiB shared buffers using four warps and writes mapped
host memory with coalesced `st.global.cg.v4.u32` operations. TMA is used only
for local GPU-to-shared input operands wider than 2 KiB. No host output is issued
through a bulk/TMA store. The earlier TMA-output helpers remain as historical
CPU-model code, not the active submitted kernel.

Each CTA retains its layer/KV ownership and caches only the layer addresses it
uses. Tokens join a tile only across a complete layer axis and within one mapped
64-token page. While one buffer drains, the next input fills the other. Every
producer waits for its own input completion. For rows up to 2 KiB, the same
thread drains exactly the vectors it filled, using the existing row/layer/stripe
ownership. Those threads do not publish shared bytes to one another, so neither
CTA-wide publication nor reuse barriers are needed in that path. Each thread's
drain precedes its own reuse of that buffer. For wider rows, thread zero issues
bulk input and both CTA barriers remain mandatory. The unchanged trusted context
synchronization completes ordinary host stores before reporting DONE.

All 24 original cases, including all 15 large cases, use this algorithm. The
fixed launch is 256 blocks by 128 threads with no shape or host selection rules.
Static shared allocation is 32,784 bytes. There is no baseline fallback for any
proposal geometry, no additional GPU scratch or host ABI. The setup healthcheck
checks installed files only. Both full validators enforce the same Gen5 x16
admission before submitted compilation or timing; no PCI address, VM class or
measured performance selects a host.
Generic dimensions use an independent exact vector-copy fallback.

## Why the output path changes

HEAD af936cb collection 41307730451 completed all six evaluations. Four Gen5
results were 1.0212--1.0232x, but Test 3 was 0.911076x with all 24 cases slower
and all 14 identity controls passing. Both warp-input and bulk-input cases
regressed. On its contiguous 1 GiB case, baseline reached 49.119 GB/s and the
candidate 44.108 GB/s. This rules out treating the issue as merely input warp
count or ordinary baseline identity noise. It motivates removing dependence on
bulk mapped-host output; it does not prove that TMA alone caused the regression.

The measured d91561efd SM-output source produced Gen5 results of
1.014119x, 1.026646x and 1.030545x; it has no result on the earlier regressing
00:09.0 host class. The current local change preserves that source's input
producer and cached addresses, changes output ownership, and removes two CTA
barriers per tile only where there is no cross-thread dependency. This applies
to 21 of the 24 cases, including 12 large cases; the three D=2048 cases retain
their bulk-input synchronization. Static ownership removes a concrete cost but
does not establish the size of the remaining optimization range.

The kernel at 07b45221b has three valid full measurements at 1.021875x,
1.025262x and 1.032929x; all 24 cases improve in each completed evaluation.
The collection still failed because two startup healthchecks aborted and one
paired test did not start. The subsequent 8817daae2 identity collection
completed five evaluations and stopped Test 3 in a trusted stability control.
The current local change polls both work streams and then performs the same
final context synchronization, inside timing. It changes no kernel or plan and
has no hosted result on the resulting protocol. REFERENCE_RESULTS.md records
the source/protocol distinctions and incomplete outcomes.
The unchanged kernel's SM90 compilation uses
56 registers, 32,784 shared bytes and no spills, matching the measured source's
resource counts. An independent per-thread CPU schedule checks the actual
fill/drain helpers against a scalar byte oracle, including buffer reuse while
other threads lag. CPU scheduling is not a CUDA race-detector or latency test.
The score, target, workload, baseline, neutral wake, full measurement estimator,
sample counts, every-call resets and byte checks remain unchanged.

## Engineering references

NVIDIA CUDA 12.8.1 Best Practices, zero copy: coalesced one-pass mapped-host
accesses on discrete GPUs.
https://docs.nvidia.com/cuda/archive/12.8.1/cuda-c-best-practices-guide/index.html#zero-copy

PTX 12.8, cp.async.wait_group: completion makes the executing thread's copies
visible to that thread. The non-bulk path therefore consumes only its own
vectors; the bulk-input path retains cross-thread publication barriers.
https://docs.nvidia.com/cuda/archive/12.8.0/parallel-thread-execution/index.html#data-movement-and-conversion-instructions-cp-async-wait-group-cp-async-wait-all

The existing direct/shared comparison code informed the scheduling. Its old
screening gains and failed confirmation are not promoted to evidence for this
source. Input TMA and mbarrier semantics follow PTX 12.8.
https://docs.nvidia.com/cuda/archive/12.8.0/parallel-thread-execution/index.html
