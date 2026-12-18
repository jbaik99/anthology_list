# Page mapping and K/V address reuse

## Decision and measured starting point

The initial page-fused reference replaced `direct_page_stream8` (32x128) with
`direct_page_fused` (128x256) across every geometry. Its hosted primary gains
and large-transfer regressions are recorded in ../REFERENCE_RESULTS.md.
The revised reference retains page-fused for one through four pages and uses
unchanged upstream 32x128 for empty or larger requests. The page-count rule is
fixed before execution; it does not use timing, host state or mapping mode.
The page-fused kernel itself remains generic and unchanged. The trusted starter, workload,
target, timing, pair count, allocator and correctness checks are unchanged by
this candidate change. This implements the proposal's section 03 opportunities:
vector width, thread-to-token/layer mapping and independent work per thread.

Request 40839787939 / collection 40851449736 provides the following observations:

| Submission | Host link | Primary 24-case ratio | Full evaluation |
|---|---|---:|---|
| standard vector_128, run 1 | PCIe 32 GT/s x16 | 1.0528915924 | Incomplete |
| old stream8, run 2 | PCIe 16 GT/s x16 | 1.0099800408 | Completed; wrapper failed |
| standard vector_128, run 3 | PCIe 32 GT/s x16 | 1.0814827842 | Incomplete |

These are not same-host comparisons between the two methods. They motivate
investigating vectorized parallel traversal; they do not prove it beats stream8
or that the new kernel reaches 1.05. On L64/D256/P1, the vector control's
three-mapping aggregates were 1.19292 and 1.25724 on its two hosts. This is
consistent with an opportunity in parallelizing the starter's serial layer
loop, but is not a profiler attribution or a promised new-kernel speedup.

## External basis and implementation choice

1. NVIDIA's [vectorized memory access article](https://developer.nvidia.com/blog/cuda-pro-tip-increase-performance-with-vectorized-memory-access)
   explains 128-bit accesses and the register-pressure/parallelism trade-off.
   Use one `uint4` from K and one from V at a time; remove stream8's array of
   eight live vectors. Alignment follows the supplied allocations and widths.
2. NVIDIA's [grid-stride loop article](https://developer.nvidia.com/blog/cuda-pro-tip-write-flexible-kernels-grid-stride-loops/)
   explains lane-contiguous access with a fixed grid. Partition each page
   across a group of CTAs, with consecutive threads owning consecutive vectors.
   The global launch matches the measured vector control, 128x256. This is a
   starting configuration, not a locally measured optimal grid.
3. The [CUDA Best Practices Guide](https://docs.nvidia.com/cuda/cuda-c-best-practices-guide/)
   sections "Zero Copy" and "Division Modulo Operations" recommend coalescing
   mapped-host accesses and avoiding costly integer division where possible.
   Store each destination vector once. Specialize common L/D arithmetic and
   hoist invariant metadata/address decoding out of the element loop.
4. NVIDIA [CUTLASS fast_math.h](https://github.com/NVIDIA/cutlass/blob/main/include/cutlass/fast_math.h)
   provides a concrete example of moving repeated div/mod work into reusable
   arithmetic and using shifts/masks for power-of-two divisors. No CUTLASS code
   or dependency is imported. Here constant templates and an exact recurrence
   eliminate repeated decoding when the current shape and stride permit it.

These sources support mechanisms, not a performance claim for this task.

## Work and address derivation

Let V=D/8, R=L*V and Q=64*R be the number of uint4 vectors in one K or V page.
For G=min(pages, blocks), block b belongs to group g=b mod G and rank floor(b/G).
Group g has C=1+floor((blocks-1-g)/G) blocks and owns pages g, g+G, ... .
Thread t starts at i=floor(b/G)*threads+t and steps by S=C*threads.

Within a group, ranks and threads enumerate every residue in [0,S) exactly once.
The loop i, i+S, ... below Q therefore covers every page vector exactly once.
Groups partition request pages, and destination pages are unique. K and V are
separate allocations, so each output has one writer and no CTA barrier is needed.
Empty requests return before dividing by G. Uneven block/group ratios and idle
threads are supported; this does not require a power-of-two page count or grid.

For a page offset i:

```
column = i % V
layer  = (i / V) % L
token  = i / (L * V)
source = src_indices[64 * page] * V + token * V + column
dest   = dst_indices[64 * page] * L * V + i
```

Full-page mappings preserve token order, so the first mapping entry determines
all 64 token indices. K and V share the mapping and offsets but load their own
layer pointers and values. All arithmetic uses current input, including repeated
source pages. Destination/source addresses use 64-bit arithmetic; local page
offsets fit 32 bits under L<=64 and D<=2048.

When S % R == 0, adding S leaves layer and column unchanged and increments token
by S/R. Consequently the next source offset is source + S/L. Decode once and
reuse both layer pointers through that page's loop. All 24 primary workloads
meet this condition at 128x256; it is checked arithmetically for every input.
Otherwise, use the general decoder on every iteration. The general path still
reuses page mappings and K/V offsets. No workload is omitted or substituted.

Compared with flat vector_128, the invariant loop removes its four per-iteration
64-bit metadata loads (two token indices and two layer pointers), amortizing
them over a page. Compared with stream8 it also shares K/V decoding and reduces
live payload registers. This is a source-level work reduction, not a measured
claim that metadata reads or register pressure dominated execution.

## Local verification and remaining evidence

CUDA 12.8.93 compiled the submitted source to compute_90 PTX and sm_90 cubin
using the runtime's optimization and device-code settings. Final ptxas output:
34 registers, zero spills, zero stack, no barriers. The old stream8 binary used
70 registers and the flat vector control used 28. PTX retains 128-bit global
loads/stores; no external device symbols or module-level global storage occur.
Register counts alone do not establish occupancy, latency or transfer bandwidth.

The CPU suite executes the actual source against an independent indexed-copy
oracle: all primary shapes/mappings, empty/single pages, duplicate sources,
generic dimensions, irregular grids, idle CTAs, page-count boundaries and guards.
An additional test executes all 15 full-sized large regression cases. CPU tests
cannot validate GPU race behavior, host-memory visibility or performance.

The official reference entrypoint only packages this source. It performs no
nested validation/control sweep and does not touch the evaluator lock or reports.
The revised package still needs GPU qualification. In particular, evidence beyond the standard
vector comparator and the review's measurement-noise finding remain open; neither
CPU correctness nor smaller compiled code closes those findings.
