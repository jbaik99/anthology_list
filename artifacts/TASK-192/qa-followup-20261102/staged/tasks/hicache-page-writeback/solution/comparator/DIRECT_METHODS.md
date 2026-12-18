# Direct-kernel author candidates

These are independent implementations of the original WritebackArgs direct ABI.
They are author comparison code, absent from both agent and verifier images.
The target remains the fixed 24-case complete-call metric; every byte is required.

## Page-owned streaming

`direct_page_stream4` and `direct_page_stream8` assign CTAs to a destination
page for either K or V, reusing its mapping and destination base across slices.
When several CTAs share a page, disjoint slice strides partition the page even
when the grid is not a multiple of the number of page/KV groups. Full-page/token-order
invariants permit derivation of within-page offsets without repeated index loads.
Four/eight independent uint4 loads precede stores. Common L/D values specialize
address arithmetic; generic dimensions use the same algorithm. Unlike the old
warp-row implementation, slices may cross rows and K/V use separate CTAs.

Hypothesis: reduce repeated address work and load stalls between coalesced host
stores. Risks: extra work distribution, register pressure or an already saturated
link can eliminate the gain. SM90 uses 48/70 registers respectively, without spills.

## Shared-memory pipeline

`direct_shared_pipeline` groups up to four layers and 1/2/4/8 tokens into a tile,
for one page and K or V. Two 16 KiB buffers use 32 KiB shared memory. cp.async.cg
fills in source layer order; vector host stores drain in destination token/layer
order. The next fill overlaps the current drain. No global scratch or external
D2H calls are used, and the original context-synchronization boundary remains.
Both L and D specialize tile decoding/address arithmetic for common dimensions;
other dimensions use the same algorithm with runtime dimensions.

Each thread waits for its async copies before a CTA barrier permits consumption.
A second barrier protects buffer reuse; the final issued copies are drained.
Hypothesis: separate favorable read/write orders without staging's extra HBM
write/read and per-chunk launch/event/copy costs. Risks: barriers, shared traffic,
bank behavior and occupancy can outweigh overlap. SM90 uses 32 registers and
32 KiB shared memory, without spills. CPU models cannot validate CUDA races.

## Source basis and limits

- NVIDIA nvbandwidth at 82fc4e8c6afa0babb8687793678f615b3b8d793e uses independent
  vector preloads before stores. Its contiguous/repeated benchmark is not our
  indexed-copy workload or oracle:
  https://github.com/NVIDIA/nvbandwidth/blob/82fc4e8c6afa0babb8687793678f615b3b8d793e/kernels.cu
- CUDA 12.8.1 documents global-to-shared asynchronous copies and staged pipelines:
  https://docs.nvidia.com/cuda/archive/12.8.1/cuda-c-programming-guide/index.html#asynchronous-data-copies
  Here the async direction is local HBM to shared memory; host writes remain
  ordinary SM vector stores, not TMA host transfers.
- CUTLASS illustrates the 16-byte cp.async.cg instruction convention:
  https://github.com/NVIDIA/cutlass/blob/main/include/cutlass/arch/memory_sm80.h
  No CUTLASS dependency or library implementation is included.

The CPU model now checks 152 scenarios with five paths each: both streaming kernels,
specialized shared addressing, generic shared addressing and the new
[page-fused reference](PAGE_FUSED.md). A separate page-fused check covers all 15
full-sized large regression cases. The common model exercises
contiguous/reversed/scattered mappings, duplicate sources,
empty/single/full-page counts, generic and partial layer tiles, all output and
untouched guards/source/mapping bytes. Large geometries use reduced CPU page
counts; this is not a full GPU performance matrix. The original e8c0e2d8 comparison
used 32×128 and 128×128 launches for all three entrypoints. The current adaptive
comparison retains all three at 32×128, replacing larger direct launches with
historical warp-gather controls and page-reuse gathering. The upstream
128×128 control separates launch changes from new-method gains. Geometry-only
selection is allowed; no data, mapping
mode, seed, host or evaluator identity controls the plan.

The e8c0e2d8 GPU run passed full-byte correctness checks, but the selected 24-case
confirmation aggregate was 0.913851x. Screening and confirmation used unchanged
execution configurations but different inputs and contexts; the large reversals
have no isolated causal explanation in those logs. The best individual screen
was stream8 at 32×128 (1.037460x), not a separately confirmed result.
The optional fixed recovery mode compares stream8 and shared-pipeline at 32×128
with historical warp-gather, page-reuse gather, flat-gather and identity across the entire matrix
twice, without generating a geometry-specific combination. No measurements yet
exist for that mode. See [RECOVERY.md](RECOVERY.md).
