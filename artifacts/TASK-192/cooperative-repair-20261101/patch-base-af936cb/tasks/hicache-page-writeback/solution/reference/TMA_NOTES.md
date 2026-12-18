# Indexed host-row streaming implementation

## Current algorithm

The kernel assembles a 32 KiB tile in final host-destination order, writes it
with one bulk store and waits only until that store has read its shared-memory
source before reusing the buffer. Earlier host writes may continue while the
next tile is assembled. A full bulk-group wait at exit completes every host
write before the kernel returns. Runtime context synchronization is retained.

Each tile contains adjacent layers of one token, or several consecutive tokens
when the complete layer dimension fits. Multiple tokens are joined only within
one 64-token mapping page. Generic dimensions that cannot form this complete
tile retain the existing 8 KiB host-row path; none uses the baseline as a fallback.
Every original proposal geometry uses the new 32 KiB path, under all mappings.
All 24 cases, including the fifteen large transfers, keep equal primary weight.

Source operands up to 2 KiB use a warp's `cp.async` gathers. Wider operands use
bulk loads and a transaction barrier. Layer addresses and current-page mappings
are cached only for this call. The warp issues eight 4 KiB input groups per tile,
waits for all eight, publishes its writes and synchronizes before the leader
submits the output. After the leader's source-read wait, another warp barrier
releases shared storage to all producers. The bulk-input path has one producer
and retains its transaction-barrier phase between tiles.

A fixed 256-block, 32-thread launch applies to every request size. This offers
more independent CTAs than the preceding 128-block launch; it is not selected
by measured performance, mapping class or host identity. The 32 KiB data buffer
and one barrier occupy 32,784 bytes, down from the preceding 49,152-byte
three-buffer design. The generic path shares the same allocation. No dynamic
shared-memory opt-in, host ABI extension or scratch allowance change is needed.

## What work is removed

Compared with the preceding local 16 KiB producer, output issue, commit and tile
traversal counts halve on 21 cases. The three wide-input cases previously kept
8 KiB tiles, so their counts fall to one quarter. Compared with the original
8 KiB host-row output, all 24 cases now issue one quarter as many stores.
Payload bytes, source reads and required destination writes are preserved.
For L16/D256, four complete host rows share one store; L32/D256 joins two.
The wider original geometries emit one contiguous group of layers per store.

The old pipeline overlapped future input tiles with a previous output's shared
read. The new pipeline releases its single shared buffer after the current
output's shared read, while remote writes continue. It trades that input-prefetch
overlap for fewer output operations, less shared storage and more independent
CTAs. Source-read completion is deliberately distinct from remote-write
completion. These structural changes are not measured latency improvements.

## Evidence and limitations

The byte/ownership CPU model executes the actual tile, mapping and input-gather
helpers. It checks sources, mappings, full output, unselected bytes and guards,
including all fifteen full-sized large cases. It exercises page boundaries and
repeated sources. Delayed host writes survive shared-buffer reuse in the model.
Omitting source-read completion, final-write completion, per-lane input waits or
warp publication must fail. This model does not simulate Hopper timing or prove
CUDA memory ordering. Native SM90 compilation checks resources and instructions.
Actual GPU results, when authorized, must identify this exact source and plan.

Earlier measurements and the preserved measured source are recorded in
`../REFERENCE_RESULTS.md` and `measured_52e84ae9/`. The partial 1ff00883 collection
completed four evaluations at geometric-mean speedup 1.0272552261x and failed in
an independent identity control before finishing all six. It measures neither
this implementation nor the current v8 timing protocol. Its status and numbers
are unchanged. No gain over the fixed vector control is inferred from it.

The order-stratified Q25 estimator, independent neutral wake, unchanged identity
limits, fresh random non-answer destinations and every-call full byte checks
remain in place. This revision changes device scheduling and the launch plan;
it does not change those measurement rules, the original baseline, case weights,
reward formula or the 1.05x provisional engineering target. Target attainability
and solution-tier separation are performance questions; operation counts alone
do not establish them.

## Design references

[NVIDIA nvbandwidth kernels.cu](https://github.com/NVIDIA/nvbandwidth/blob/main/kernels.cu)
(file blob `e6fa20c5e9e5f76d02426fe155f33a99fff28781`, Apache-2.0) uses a 32 KiB
single-buffer TMA copy and a source-read completion wait before reuse. This is
an independent indexed-layout adaptation of that scheduling idea. Its benchmark
explicitly disclaims destination-consumption readiness. This task retains a
full destination wait at exit and complete-call synchronization. Its contiguous
copy bandwidth is not evidence for this indexed workload.

[NVIDIA PTX 12.8](https://docs.nvidia.com/cuda/archive/12.8.0/parallel-thread-execution/index.html)
defines per-thread input completion, async-proxy ordering, transaction barriers,
and the distinction between bulk source-read and full destination completion.
The [Hopper tuning guide](https://docs.nvidia.com/cuda/archive/12.8.0/hopper-tuning-guide/index.html)
documents the 48 KiB static-shared limit; this allocation remains below it.

[FlashInfer's async-copy wrappers](https://github.com/flashinfer-ai/flashinfer/blob/main/include/flashinfer/cp_async.cuh)
illustrate commit/wait use. [When and Why to Use TMA](https://arxiv.org/abs/2610.34907)
studies operand-specific input mechanisms. It does not measure this kernel's
2 KiB input-policy boundary or justify assigning its speedups to this task.
