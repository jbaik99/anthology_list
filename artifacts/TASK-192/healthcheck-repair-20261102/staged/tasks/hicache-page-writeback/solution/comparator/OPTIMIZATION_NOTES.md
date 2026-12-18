# Performance implementation and comparisons

The starter now uses the previously measured global 32×128 launch. The task still needs measurable gains
beyond strong simple strategies. Correctness fixes and a faster evaluator are
necessary measurement work, not evidence that this performance goal is met.
These are author-only comparisons. Historical gains did not separate convincingly
from noise; see TRANSFER_RESEARCH.md and DIRECT_METHODS.md for current evidence
and the new candidates. No new GPU gain is claimed.

The table and warp-kernel details below describe the earlier qualification
survey. The current bounded experiment instead screens 12 profiles, including
the two new designs documented in DIRECT_METHODS.md. Its entrypoint, comparison
rules and remaining evidence are described in ../AUTHOR_NOTES.md.

| Stage | Implementation | Purpose of the comparison |
|---|---|---|
| Starter launch | Upstream 64-bit copy, 16 global block/thread settings | Historical launch survey; the chosen 32×128 is now installed |
| Strong simple methods | Shape-specific launch, upstream gather with one/two slots and 32/256 MiB budgets, flat 128-bit direct copy at two launch sizes | Include ordinary tuning, standard staging and vectorization before evaluating further headroom |
| Optimized direct | `direct_warp_cg`, `direct_warp_wt`, each at 128/256 blocks and 256 threads | Reduce repeated addressing, expose more independent loads, compare host-store cache policies |
| Optimized staging | `gather_warp`, one/two slots and 32/256 MiB budgets | Improve gather addressing/source traversal and measure it with the actual overlap and transfer cost |
| Final realizable plan | `optimized_combo` | Choose by L/D/page count using survey data, then confirm unchanged on disjoint seeds and a second host |

`simple_combo` includes flat vectorization. `optimized_combo` must improve beyond
that complete simple comparison; making the flat vector kernel faster than the
old launch is insufficient evidence. All 30 survey profiles run the same 24
workloads. They use fresh destinations and full checks for each invocation.

The new warp-row implementation assigns one complete width row to a warp,
reuses that row's mapping and layer pointers, and specializes common layer/width
values. The generated PTX has no 64-bit divide/remainder instructions in these
three kernels; the flat direct/gather modules have two/three respectively.
This is a static instruction observation, not a measured instruction count or
speedup. Generic shape fallback remains supported.

Each lane buffers up to four K/V vector pairs before issuing stores. This raises
the compiled register count to 56 versus 28 for flat direct and 24 for flat
gather. SM90 assembly reports no spills. More independent memory operations may
help latency, but the higher register count can reduce occupancy. Both effects
must be measured rather than inferred from the source.

Direct writes traverse destination-major rows. Gathering traverses source-major
rows while still producing the required token/layer scratch layout. The runtime
continues to perform descriptor construction, chunk ordering, copy issuance and
completion inside timing. The comparison therefore includes staging overhead.

The direct variants compare `.cg` and `.wt` stores; loads use `.nc`. NVIDIA
documents these cache operations in the
[PTX ISA cache-operator reference](https://docs.nvidia.com/cuda/archive/12.0.0/parallel-thread-execution/index.html#cache-operators).
They do not replace completion synchronization. No cache-policy advantage is
assumed, and a candidate that loses to the simple method is not forced into the
selected plan.

CPU tests execute the actual device indexing/dispatch code with ordinary memory
load/store substitutes. They cover all 12 specialized L/D combinations, a generic
shape, empty and single-page calls, unordered source/destination pages, nonzero
chunk offsets and partial chunks, and check complete destinations, untouched
scratch/host regions, sources, pointer tables, mappings and guards. This does
not test PTX, GPU scheduling, cache behavior or PCIe throughput. The hosted batch
also checks each of the six entrypoints on every correctness edge, including
both one- and two-slot gather execution, before accepting its report.

Pending evidence: GPU correctness, per-case speedups, the strongest simple
comparison, gain above that comparison, identity noise, host dependence, the
achievability of the 1.20x aggregate target and whole-validation runtime. The
qualified reference source/plan must come from those measurements.
