# Proposed host-row bulk-transfer implementation

Collection 41195074213 measured predecessor source 3aed330: four full evaluations
completed and two stopped in baseline-only controls. The three completed Gen5
evaluations have a geometric-mean speedup of 1.02537301x. The fourth used a Gen4
link and remains a separately labeled non-representative result. The local source
now changes output waiting; none of those results measures this change.
The older measured 52e84ae9 source is retained in
`measured_52e84ae9/`. That collection measured 1.02204015x across six valid
evaluations; the fixed vector control measured 1.01912842x across five valid
evaluations and had one admission failure. These overlapping results did not
establish optimization headroom beyond ordinary vectorization.

## Algorithm and intended improvement

A tile owns one token and adjacent layer segments, separately for K/V. Its
largest power-of-two layer group is at most sixteen and fits an 8 KiB tile.
Source segments are bulk-loaded directly into their final destination order.
One contiguous bulk store writes the tile to the actual mapped host row. For
width 256 this combines sixteen layer segments into one 8 KiB store, replacing
the old implementation's eight separate 1 KiB stores for the same host row.
This removes the cooperative shared transpose but issues more small source
bulk loads. Whether the tradeoff improves complete-call latency is unmeasured.

The source token index and vector offset are computed once per tile and reused
across the layer gathers. This prevents the inline DMA instructions' memory
clobber from causing the same index load and offset multiplication per layer.
The compiler-generated PTX contains 29 static 64-bit global-load instructions
instead of 47, while the static bulk-copy instruction counts and 28-register,
24,600-byte shared-memory resource usage stay unchanged. These are instruction
and resource counts for the earlier index-hoist revision, not a measured latency
improvement or the resource count of the current source.

The current source additionally caches immutable layer addresses for the
lifetime of a CTA. When the grid stride spans complete layer/KV cycles, the
CTA's layer group and K/V tensor do not change. Fixed-size unrolled cache
variants keep one address per owned layer in registers, while token traversal
advances by a precomputed stride without repeated tile decomposition. Every
original performance case satisfies this ownership condition with the existing
plan. Other grids and partial layer groups keep the generic host-row path.
No large case falls back to the baseline. Source-table reads drop from 8,192
to 1,024 for 4 MiB, and from 524,288 to 512 for 1 GiB; these are operation counts,
not speedups. Native SM90 compilation uses 39 registers, 24,600 bytes of shared
memory, no stack and no spills.

The ABI's full-page token ordering permits caching each current request page's
source and destination starting indices. The token offset within that page is
added in registers. Source-prefetch and destination-emission caches are distinct
because the former runs ahead of the latter. Each cache starts empty on every
launch and reads the new mapping at every page transition. The CPU byte model
compares each derived index with the supplied expanded index and exercises
permuted/scattered pages and repeated sources. No data, output or mapping is
reused across calls.

Three shared buffers overlap input prefetch with pending output. A bulk-group
read wait after the current store has been committed completes the older output's
read from shared memory before that buffer is refilled. It does not wait for
the corresponding host write. The final full wait completes every host write.
This decouples input prefetch from remote-write completion without releasing
output early. Per-buffer transaction barriers retain phase,
and all output groups complete before exit. Only the issuing thread operates
the pipeline; a CTA-wide transpose barrier is unnecessary.

The plan uses 64 blocks of 32 threads for one through eight pages and 128 blocks
of 32 threads otherwise. The proposed algorithm handles every original geometry
and mapping mode, including all fifteen large cases. This public request-size
policy is fixed before GPU measurement. No measured winner selection occurs.
Empty requests return without reading the mappings. Generic dimensions and
partial layer groups retain exact byte ranges. The unchanged upstream kernel
is still compiled into the module, and remains the benchmark baseline.

## Correctness and measurements

The CPU model executes the actual tile/address helpers and checks full bytes,
guards, source/mapping preservation and unselected output. Delayed output
completion separates captured source bytes from pending host stores, checks
that unread shared buffers are never reused, and delays host writes beyond
buffer reuse. Negative controls omit the source-read wait or the final write
wait and must fail. CPU models
and native SM90 compilation do not establish GPU ordering, correctness or speed.
The complete submitted source must pass the ordinary full GPU validation.

The accepted neutral wake remains unchanged. Independent trusted-baseline
controls bracket each measured geometry; the new timing-protocol receipt is
`trusted-identity-quantile-v4`. Fixed counts are 192 pairs at up to 4 MiB,
48 at up to 32 MiB and 12 above 32 MiB for both measurements and trusted controls.
These counts address the wide baseline-only uncertainty observed with twelve
pairs; they are not selected from candidate results. The 1% case and 0.3% aggregate
bounds, 1.5x slow-call factor and 20% second-mode limit are unchanged.
Either sign of excessive identity bias or a sustained second latency mode
refuses the entire environment. Per-call dispersion remains diagnostic. Controls never load
submitted code and never examine the candidate's achieved performance. All
accepted complete-call timing remains in the isolated CPU supervisor.
Post-test instability writes a non-retryable measurement diagnostic and no reward;
the fresh-host retry marker is reserved for admission before any checked work.
All raw calls, all cases and both latency tails remain in the reports; no host,
case or trial is removed because its timing or achieved speedup is unfavorable.
The metric, correctness oracle, target and original baseline are unchanged.
Earlier protocol results cannot qualify this proposed protocol.

## Engineering references

The [NVIDIA PTX ISA](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#data-movement-and-conversion-instructions-cp-async-bulk)
defines global-to-shared bulk copies with transaction barriers and
shared-to-global bulk copies with bulk-group completion. Its memory-model
requirements, including shared-memory reuse and async proxy ordering, apply.
The [bulk-group wait specification](https://docs.nvidia.com/cuda/archive/12.8.0/parallel-thread-execution/index.html#data-movement-and-conversion-instructions-cp-async-bulk-wait-group)
distinguishes `.read` source completion from full destination completion.
NVIDIA's [Register Cache: Caching for Warp-Centric CUDA Programs](https://developer.nvidia.com/blog/register-cache-warp-cuda/)
describes register reuse and the need to avoid spilling. This implementation
uses a single DMA leader and unrolled private registers; it does not copy that
article's warp-shuffle stencil or assume the article's measured gains apply.
This is an independent byte-copy implementation, with no arithmetic conversion,
compression, skipped output, additional host ABI or change to the oracle.
