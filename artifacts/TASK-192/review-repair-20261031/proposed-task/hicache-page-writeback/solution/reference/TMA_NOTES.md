# Proposed host-row bulk-transfer implementation

This source is a local proposal with no GPU measurement. It is not the measured
52e84ae9 implementation; that source and its receipts are retained in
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
and resource counts, not a measured latency improvement.

Three shared buffers overlap input prefetch with pending output. A bulk-group
wait after the current store has been committed completes the older output
before its buffer is refilled. Per-buffer transaction barriers retain phase,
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
completion also checks that no live shared output buffer is reused. CPU models
and native SM90 compilation do not establish GPU ordering, correctness or speed.
The complete submitted source must pass the ordinary full GPU validation.

The accepted neutral wake remains unchanged. Independent trusted-baseline
controls bracket each measured geometry; the new timing-protocol receipt is
`trusted-identity-guard-v2`. Either sign of excessive identity bias, dispersion
or a second latency mode refuses the entire environment. Controls never load
submitted code and never examine the candidate's achieved performance. All
accepted complete-call timing remains in the isolated CPU supervisor.
All raw calls, all cases and both latency tails remain in the reports; no host,
case or trial is removed because its timing or achieved speedup is unfavorable.
The metric, correctness oracle, target and original baseline are unchanged.
Earlier protocol results cannot qualify this proposed protocol.

## Engineering references

The [NVIDIA PTX ISA](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#data-movement-and-conversion-instructions-cp-async-bulk)
defines global-to-shared bulk copies with transaction barriers and
shared-to-global bulk copies with bulk-group completion. Its memory-model
requirements, including shared-memory reuse and async proxy ordering, apply.
This is an independent byte-copy implementation, with no arithmetic conversion,
compression, skipped output, additional host ABI or change to the oracle.
