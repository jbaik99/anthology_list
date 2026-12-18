# Write-back execution contract v1

The ABI is `/workspace/writeback_abi.cuh`. A kernel entry point is
`extern "C" __global__ void name(WritebackArgs args)`. Index arrays hold token
indices, not page numbers; only the first `pages * 64` entries are accessible.
Layer pointer tables contain `layers` addresses. Each source layer contains
`8192 * width` opaque 16-bit words. Each destination is `[8192, layers, width]`.

## Direct execution

`dst_k` and `dst_v` are device aliases of pinned host destination buffers.
Use the actual index arrays. `first_page` is zero and `chunk_pages == pages`.
Both scratch pointers are null. `items_per_warp` is the ceiling of
`pages * 64 / (blocks * threads / 32)` for the selected launch.
An empty request completes without launching a submitted kernel.

## Staged execution

Each launch receives one chunk of entries in request order. `first_page` is
its offset within that order and `chunk_pages` its actual length, including a
shorter final chunk. Each scratch buffer has logical layout
`[chunk_pages * 64, layers, width]`. Pack the selected entries in mapping order;
token order within each page and layer/width order remain unchanged. Use only
that range in the supplied slot. Every staging element must be written before
transfer. Source and destination index arrays remain unchanged.

There are one or two slots. The shared scratch requirement is
`2 * slots * chunk_pages_in_plan * 64 * layers * width * 2` bytes, at most
256 MiB. The runtime reserves bounded buffers before a request and clears them
before every call. Source/destination guard regions are separate fixed overhead,
not usable scratch. Device module globals and constants that allocate storage,
device allocation, and unresolved device runtime functions are unsupported.
Registers and statically allocated shared memory within device limits are allowed.

Specify either `chunk_pages` or `chunk_bytes`. The latter is a K+V payload
budget per chunk: the runtime clamps it to `256 MiB / slots`, divides by the
current K+V page size, and clamps to 1..requested pages (one for an empty call).
At least one whole page must fit the total scratch limit. This supports the
same byte-budget policy across different geometries without enumerating them.

The runtime builds maximal contiguous copy runs within each chunk. A run can
extend only while both packed scratch addresses and destination addresses are
consecutive. K and V are copied separately. A contiguous chunk takes two D2H
descriptors; a fully scattered chunk takes up to twice its page count.
Each descriptor uses an asynchronous D2H copy. Descriptor construction, copy
submission and final synchronization are included in complete-call time.

A compute stream launches gathers. A copy stream waits for gather completion
and issues D2H copies. Reusing a slot requires the compute stream to wait for
that slot's prior copies to finish. Final completion synchronizes the owning
CUDA context, including both streams. One-slot plans use the same dependencies
and cannot overlap a new gather with a previous transfer into that slot.

## Build and plan

The fixed compiler emits SM90 device code from `kernels.cu` with C++17 and O3.
PTX is checked for unsupported external runtime symbols and module storage,
then assembled using the installed toolchain. There is no submitted host-code
entry point. Up to 32 optional flat `.cuh` headers are allowed; each submission
compiler input is at most 1 MiB and total compiler-input text at most 4 MiB.
The plan has a separate 1 MiB limit. A replacement ABI is rejected. Documentation,
helper scripts and other non-input files are ignored, including their names,
contents and sizes. Documentation headings never affect validity or performance.

`plan.json` requires `version`, `default`, and `rules`. Rules match exact
geometry fields only; the first match wins. Direct entries have `form`, `entry`,
`blocks`, `threads`. Staged entries also require `slots` and exactly one of `chunk_pages` or
`chunk_bytes`.
See `/workspace/plan_schema.json` for bounds. Unknown fields, duplicate JSON
keys, nonintegral numbers, booleans used as dimensions, and oversized scratch
requests are rejected. No user-specified path or host address is accepted.

## Completion and latency

Complete every request using its current source data and mapping. Do not assume
that destination or scratch buffers contain data from a previous call. Source
data, mappings, and unselected destination regions must remain unchanged.

Complete-call latency starts at request release and ends when the result is
CPU-visible and completion has been delivered to the caller. It includes plan
request/response IPC, launch setup, descriptor construction, GPU work, transfers,
and synchronization. Geometry-only plan selection and command serialization
precede request release. A separate CPU process measures elapsed time; its clock
state is never mapped into the CUDA process. Before the clock starts, a
readiness handshake performs a 32 MiB device-to-host copy and four 32 MiB SM
copies to mapped host memory on separate trusted buffers. The SM copies use
`hicache_wake` from a dedicated trusted module with 256 blocks of 128 threads;
neither timed module's function is invoked. It neither releases the request
nor touches its data. The supervisor
and worker run on separate allowed CPU threads,
preferring distinct physical cores on the GPU-local NUMA node. Both actively poll
the command/response pipes during the timed request, and the CUDA context uses
spin synchronization. The request, its CUDA work and final response remain
inside the measured interval. The supervisor restores its prior CPU affinity
when the worker closes. No timing/completion state is placed in GPU-accessible
shared memory.
The report includes empty-transfer timings and a control-message round-trip
diagnostic, with both blocking and readiness-handshake samples, so that fixed
overhead remains visible. Reports record the selected CPU threads and cores.
Compilation, module loading, fixed allocations, input preparation, and output
checking are outside the measured interval.

Each call has a 30-second limit, compilation a 300-second limit, and full
validation a 7000-second execution budget. Exceeding the per-call limit
invalidates the submission. Full-budget expiry also invalidates a submission
when submitted execution, including the active call, consumed more than half
of elapsed validation time. Other trusted preparation or baseline timeouts are
environment failures.

Bulk input and output snapshots use ordinary CPU mappings only during preparation
and checking. The worker unmaps input transport before acknowledging preparation;
it creates the output snapshot after context synchronization. Neither mapping is
registered with CUDA. The CPU supervisor still compares every destination and
source word after every warm-up and measured invocation, including unselected
regions. This transport does not replace full comparison with a digest.

Before allocating the retained host pool, the worker attempts to bind its CPUs
and memory policy to the GPU-local NUMA node. CUDA allocates a cacheable pinned
pool with CU_MEMHOSTALLOC_DEVICEMAP; the worker checks the returned flags and
obtains its device mapping. There is no allocation-backend fallback. This
standardizes the allocation API and caching flags, but does not prove physical
NUMA locality or equal bandwidth on different machines. Both modules retain the
same pool. The admission probe uses the same allocation path. The report records
affinity, binding errors, allocation flags,
allocation method, PCIe link speed/width and sampled destination-page locations.
Denied topology queries remain explicit. Per-call payload bandwidth and
per-order median ratios are retained. Every raw sample and correctness result
is retained, including both tails of the latency distribution.
Full validation requires an observed Gen5 x16 PCIe link. Quick validation also
accepts a consistently observed Gen4 x16 link, labels its timing unrepresentative
of full validation, and writes quick.json only. Unknown links, reduced width,
changing receipts and full validation on Gen4 remain unsupported. Memory
isolation admission remains required in every mode before candidate execution.

Full validation reports the approved proposal's 24 performance workloads and
four correctness edge cases. All 24 performance cases, including the fifteen
large transfers, contribute equally to the aggregate. There is no advisory-only
subset. Each has two checked warm-up pairs. Fixed timed-pair counts are 192
at up to 32 MiB and twelve above 32 MiB. Each measured block of four pairs has
two occurrences of each first module in a seeded random order. Counts and
orders are fixed before measurement, independently of results. Private references
and immutable CPU input transport are staged once before either call of each
pair. Both calls then perform the same worker-side reset from that input.
Every pair stages its fixture anew, including reuse of the same fixture object.
Every call starts from fresh non-answer contents and receives full byte checks.
For every pair, the runtime computes the log of the baseline-to-submission
complete-call latency ratio. It takes the median log ratio separately for each
execution order, averages the two medians and exponentiates the result. This
preserves paired host-state information and cancels a constant multiplicative
first-call penalty. Log-space medians make swapping the two implementations
reciprocate the result, including for even sample counts. All raw samples remain
in the report. Per-module latency summaries are the geometric mean of the two
order-specific log-space median latencies; their ratio is diagnostic and does
not replace the paired speedup. The same fixed statistic applies to all cases,
identity controls and both environments without selecting cases or retries.
Quick validation uses `(16,256,4)`, `(16,1024,4)`, `(32,1024,16)` and
`(64,1024,64)`, scattered mapping only, plus four correctness edges. Other
geometries and the contiguous/permuted modes require full validation. It uses four timed pairs with checked warmups and omits full stability
checks. It writes `quick.json` without replacing full validation.
Detailed results are written under `/logs/verifier/`.

## Environment compatibility

Use the supplied SM90 H100 environment with mapped pinned-host memory support.
The runtime establishes process-local memory isolation before loading device
code. It supports the exact driver variants bundled with its admission guard;
ATS host-page-table access is unsupported. An unsupported configuration produces
an environment error before any submission test. It is not something to fix in
submitted kernel code. Report environment errors separately from a failed copy
or a slow implementation.

## Independent baseline stability

Before and after each measured L/D geometry, a separate worker loads the trusted
baseline into both module slots. No submitted module is loaded in that worker.
It uses the largest measured page count for that geometry, contiguous mappings,
two checked warm-up pairs and the same fixed payload-size pair count as
performance measurements, balanced by order.
Every call gets fresh non-answer output and full source/output/mapping checks.
The baseline controls and all raw call timings remain in the report.

Fixed bounds reject a control with identity deviation above 1% or more than
20% of either module's calls above 1.5 times its minimum. Per-call log-ratio
IQR remains diagnostic because it combines order effects with individual-call
jitter; it is not uncertainty of the balanced latency statistic. The complete control aggregate must also be within 0.3% of unity.
These conditions depend only on trusted baseline calls, never the submission's
latency or achieved improvement. Either sign is treated symmetrically. A failed
control fails the measurement before a result is written; it does not
remove individual samples, choose favorable cases, or turn failure into zero.
A failed stability check retains diagnostics and produces no performance result.
Hardware incompatibility is checked before starting measurements; later failures
do not select a different measurement.
The ordinary candidate timing, correctness oracle and equal case weights remain
unchanged. This guard detects fixed types of instability; its presence is not
device-performance evidence or proof of optimization headroom.

CPU input refresh and complete source/destination byte checks finish before
the next timed call. They may run on up to four other allowed physical cores;
the timing processes and their sibling threads are excluded. Without spare
cores these checks run serially. Selected destination words start from
independent random non-answer values, without an invertible encoding of source
values. Every timed result still receives the same full byte checks.

Within each case, immutable source arrays are reused between pairs. Each pair
redraws its mappings and selected destination poison. Before BOTH calls, the
worker still restores every working source/destination byte, clears scratch and
resets guards. Every call retains full byte comparisons. The independent CPU
oracle is updated between pairs and never mapped into the worker. CPU input
transport refreshes only changed pages after its first complete load; this does
not skip any worker-side reset or output check. Recorded pair seeds and the
case source seed reproduce the input sequence.
