# Proposed host-row bulk-transfer implementation

## Current source-operand producer

For source-layer segments of 512, 1024 or 2048 bytes, with a complete producer
warp and fixed layer ownership, all 32 lanes gather source vectors through
`cp.async`. This applies at every supported request size, including large
transfers. Wider segments retain the bulk-input producer.
Layer bases, vector widths and loop bounds are specialized before traversal.
Four 4 KiB input groups form one 16 KiB tile; two tiles are prefetched into the
three-buffer ring. Each lane waits for its own input groups and
publishes shared-memory writes before the leader submits one TMA host store.
The leader's bulk source-read wait is followed by a warp barrier before any
producer refills the released buffer. The final full bulk wait still completes
every host write. Wider operands retain the TMA input producer; no proposal
case uses the baseline as a fallback. Generic dimensions and launch shapes retain
the existing host-row implementation.

This operand-specific choice addresses the setup cost of many small source
segments while retaining a contiguous bulk output. The H100 characterization
paper linked below studies cases where small-transfer TMA overhead is not
amortized. FlashInfer also implements warp-issued asynchronous input copies.
Those results motivate this implementation; they are not measured speedups for
this write-back operation. The fixed operand-size policy covers every mapping mode and request size.
The 2 KiB boundary is an engineering heuristic for this kernel, not a crossover
measured by the cited paper and not a selection of measured winners.

The compiled reference uses 96 registers, 49,152 bytes of shared memory, zero
stack and zero spills. The unchanged upstream kernel's machine-code hash is
identical. CPU byte models cover all nine small proposal cases, additional
widths and page counts, duplicate sources, guards and delayed buffer ownership.
They reject missing input waits, warp publication, output-read waits and final
write waits. These checks do not establish GPU ordering or performance.

Published `1ff00883` used the previous input producer and v4 timing. Its four
completed evaluations have geometric-mean speedup 1.0272552261x; validation 3
stopped after thirteen cases in an independent identity control, and test 3 did
not start. The collection failed. None of those timings measures this producer.

## Earlier source history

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

The warp producer emits 16 KiB per output instruction. It chooses a power-of-two
layer group, at most 32, that fits the tile. If the full layer dimension occupies
less than 16 KiB, consecutive tokens inside the same mapping page fill the tile.
Otherwise one contiguous layer segment of a token fills it. This halves output
issue/commit/read-wait and traversal counts on all 21 warp-input proposal cases,
including twelve large cases, relative to the preceding 8 KiB producer. Source
payload bytes and the number of 16-byte input copies do not change. For the
4 MiB geometry, two complete host rows share one 16 KiB store. For L32/D256 one
full host row is stored at once; the wider cases store contiguous layer groups.
No group crosses a page or joins discontiguous layer slices. The CPU model
exercises 1--32 rows per tile, page permutations and repeated source pages.

The two producers share a union: three 16 KiB warp buffers occupy exactly the
48 KiB static-shared limit; the mutually exclusive bulk producer uses its three
8 KiB buffers and transaction barriers in the same storage. This requires no
extra launch argument, dynamic-shared opt-in or change to the ABI. Increased
register/shared-memory usage is an explicit tradeoff, not evidence of reduced
latency. The warp uses four input groups per tile and waits until at most four
future groups remain before publishing its current tile to the output leader.

The retained bulk producer's tile owns one token and adjacent layer segments, separately for K/V. Its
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
not speedups. That source used 39 registers and 24,600 bytes of shared memory;
that revision used 48 registers, with no stack or spills. The current 16 KiB
combined kernel's resources are recorded above.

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
output early. Per-buffer transaction barriers retain phase in the bulk-input
path, and all output groups complete before exit. Its single input producer
needs no cooperative transpose barrier. The warp-input path instead requires
the per-lane waits and warp barriers described above.

The plan uses one global launch of 128 blocks of 32 threads with no shape
rules. Relative to the previous 64-block small-request plan this supplies twice
as many CTAs; no latency improvement is inferred from that count alone. The proposed algorithm handles every original geometry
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

The independent neutral wake now copies 32 MiB through the copy engine and
performs four 32 MiB SM copies using 256 blocks of 128 threads. It retains its
dedicated trusted module and separate buffers, invokes neither timed function,
and runs identically before both timed calls. The former 24-block launch could
offer work to at most 24 SMs at once. The larger grid offers more than one H100
SM wave and longer fixed traffic to reduce the idle-to-active transition's share.
It does not guarantee all SMs are scheduled or eliminate link/IOMMU episodes.
The extra fixed traffic is 140 MiB per call and lies outside the timed request;
the payload, timed boundaries and timeout classification are unchanged.
Independent trusted-baseline
controls bracket each measured geometry; the new timing-protocol receipt is
`trusted-order-quantile-v8`. Fixed counts are 192 pairs at up to 32 MiB
and 12 above 32 MiB for both measurements and trusted controls. Each measured
four-pair block contains two occurrences of each first module in a seeded random
order. The supervisor materializes private references and stages immutable CPU input
once before entering either call of a pair. Both calls then execute identical
worker-side resets from that staged input. Every new pair explicitly restages
its fixture, including deliberate reuse of the same CPU fixture object. Counts and ordering are fixed before measurements; the
medium-case increase is based on baseline-only uncertainty, not candidate gains.
CPU input refresh and all four full source/destination byte comparisons may use
up to four separate allowed physical cores, excluding both timing cores and
their siblings. All CPU tasks join before the next ARM handshake; timing refuses
to begin while any bulk CPU operation is active. Systems without spare cores
use the same operations serially. This reduces off-clock preparation overhead
without changing the timed work, bytes checked, or the 7,000-second budget.

Selected destination words retain independent random initial values, with only
accidental answer matches resampled. The previous answer-XOR poison encoded an
invertible answer in the worker's destination; it is not retained. A CPU negative
control confirms that destination inversion cannot produce the required copy.
The existing one-word-per-page no-copy negative control remains mandatory.
The 1% case and 0.3% aggregate
bounds, 1.5x slow-call factor and 20% second-mode limit are unchanged.
Either sign of excessive identity bias or a sustained second latency mode
refuses the entire environment. Per-call dispersion remains diagnostic. Controls never load
submitted code and never examine the candidate's achieved performance. All
accepted complete-call timing remains in the isolated CPU supervisor.
Post-test instability writes a non-retryable measurement diagnostic and no reward;
the fresh-host retry marker is reserved for admission before any checked work.
All raw calls, all cases and both latency tails remain in the reports; no host,
case or trial is removed because its timing or achieved speedup is unfavorable.
The correctness oracle and original baseline remain unchanged. The estimator
now computes Q25 separately for each execution order, then geometrically
combines the two ratios. This removes pooling across order-dependent host
states. The engineering target changes from 1.10 to 1.05 for the original
24-case matrix; it is a domain-informed target pending project calibration,
not a new measured result or a proof of separation from vectorization.
Earlier protocol results cannot qualify this proposed protocol.

## Attainable-target evidence

The author evidence reader requires six valid representative evaluations for
each identity/vector/reference collection, at least three GPUs each and an
identical timing receipt. It reports a proposed engineering target only when
the worst per-case reference envelope exceeds the best baseline/vector envelope
by ten times observed identity deviation and three times each profile's range.
The proposal rounds the achieved reference envelope down. It neither edits the
task target nor changes reward, validity or host-admission rules. If evidence
overlaps, it emits no proposed target. Project calibration still determines the
final target; an arbitrary 1.10 is not treated as demonstrated attainability.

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

The independent warp-input implementation also follows the instruction semantics
illustrated in [FlashInfer's async-copy wrappers](https://github.com/flashinfer-ai/flashinfer/blob/main/include/flashinfer/cp_async.cuh).
The operand-selection rationale is informed by
[When and Why to Use TMA](https://arxiv.org/abs/2610.34907), a Hopper
characterization study. Neither framework code nor the paper supplies a claimed
performance result for this task.

The [Hopper tuning guide](https://docs.nvidia.com/cuda/archive/12.8.0/hopper-tuning-guide/index.html)
documents the 48 KiB static-shared limit. Its occupancy tradeoffs apply to the
larger tile; compilation verifies capacity and absence of spills, not throughput.
