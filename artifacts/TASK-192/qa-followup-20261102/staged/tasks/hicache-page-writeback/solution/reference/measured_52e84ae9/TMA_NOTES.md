# Fixed SM90 bulk-transfer reference

`tma_rows.cuh` is the single implementation selected for final GPU validation.
The measured row-owned implementation is retained as a historical control.
The new source has no hosted latency measurement yet; compilation and CPU
checks are not reported as GPU measurements.

## Engineering basis

The [NVIDIA PTX ISA](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html#data-movement-and-conversion-instructions-cp-async-bulk)
defines descriptor-free 1D global-to-shared bulk copies completed through an
`mbarrier`, and shared-to-global bulk copies completed through a bulk group.
The [CUDA synchronization documentation](https://docs.nvidia.com/cuda/cuda-c-programming-guide/index.html)
and [cuBLASDx Hopper guidance](https://docs.nvidia.com/cuda/cublasdx/performance_guide_api_hopper.html)
require async-proxy fences and explicit completion before shared data is reused.

The implementation transfers opaque bytes; there is no floating-point conversion,
compression, skipped output, new host launcher, or extra GPU scratch allocation.
It attempts to reduce the address-generation and per-vector SM store overhead
in direct write-back, rather than changing the baseline or eliminating work.
The idea is an optimization hypothesis, not evidence that the PCIe ceiling rises.

## Algorithm

- A tile owns two adjacent layers and a power-of-two token slice of one page,
  separately for K/V. An odd final layer is supported. All mapping modes use
  the actual request indices. Token order inside a page is the public contract.
  Layer pairs are the innermost grid dimension, so adjacent CTAs cover adjacent
  host segments of the same token slice rather than all starting on one layer
  pair. This exposes the layer dimension concurrently across all geometries.
- Thread zero issues two contiguous GPU-to-shared bulk reads. CTA threads
  transpose the tile from layer-major to token-major storage. Thread zero issues
  one contiguous mapped-host bulk write per token for the two-layer segment.
- Two input and two output buffers overlap loading, transposition and writing.
  Each tile is at most 8 KiB, for 32,784 bytes of static shared memory including
  barriers. It fits the default per-block shared-memory allowance; no host-side
  function attributes or tensor-map descriptors are required.
- All bulk addresses and byte counts are multiples of 16. The tile width is
  derived from public geometry, and the byte range never rounds into a guard or
  an unselected destination. Empty requests return before reading mappings.
- Every generic shared-memory producer executes `fence.proxy.async`, followed
  by a CTA barrier, before bulk stores consume the tile. The issuing thread
  waits until only the other output buffer's group can remain before reuse,
  and waits for ALL bulk writes before CTA exit. The existing trusted runtime
  still synchronizes the CUDA context before CPU-visible completion.

Layer/slice dimensions use masks and shifts when their sizes are powers of
two. Non-power-of-two layer counts keep the generic division path. K/V are
interleaved per page, removing division by the runtime page count. This changes
work assignment only; every tile remains fully copied.

The fixed plan uses a global launch of 16 blocks x 128 threads. It
uses the same one-through-eight-page public interval,
including every intermediate page count and generic dimensions. Requests of nine or more pages retain the same starter fallback. Every proposal
case, including all fifteen large cases, contributes equally to the metric. This is a predeclared strategy,
not a geometry-by-geometry selection from measured winners.

## Local checks and required device checks

CUDA 12.8 compiles `direct_tma_rows` to SM90 with 28 registers, 32,784 bytes of
shared memory, eight stack bytes and no spills. The CPU test executes the actual
tile decode, source/destination address and shared transpose helpers across
common and generic dimensions, empty/boundary/partial requests, duplicate source
pages and all mapping modes, comparing complete bytes, guards and sources.

CPU copies substitute for the async engines in that test. It cannot verify
device ordering, bulk-engine support for this host mapping on the hosted driver,
or performance. Before accepting the reference, run the actual official
correctness checks (fresh poison, full bytes, source/mapping/guards) and retain
every case's timing. A failure remains a failed candidate; it must not cause a
change to the oracle, guards, fixture domain or accepted device-code contract.

## Official comparison packaging

`solution/reference/profile.json` freezes exactly one of `row_owned`,
`identity`, `vector_128` or `tma_rows`. The committed final selection is `tma_rows`.
The fixed profile is committed before an authorized `/reference`; each command
uses the ordinary pipeline's three paired attempts. The wrapper only packages
the requested submission. It never launches nested validations, rewrites the
target, picks a winner, or chooses a profile based on the evaluator or host.

Review requires comparable identity, fixed-vector and TMA-reference measurements
on the repaired protocol. Historical row-owned results remain historical data,
not a fourth required benchmark tier or a substitute for the new reference's
measurements.

Changing the committed profile also changes the official baseline hash, because
that hash includes every file under `solution/`. Complete comparisons before
freezing the final profile and running the final baseline. A metadata-only
baseline write-back does not require repeating successful comparisons with the
same source and timing-protocol receipt.
