## Submitted solution

One-token host-row gather using three 8 KiB shared buffers. For source-layer
segments up to 2 KiB, a complete warp gathers data with `cp.async` directly into
final layer order, at every request size. Wider segments keep the TMA producer.
One TMA bulk write emits each tile. Per-lane input waits, cross-proxy publication
and warp synchronization make the gathered data available to the output leader.
Buffer reuse waits for the preceding bulk source read; a full wait at exit
completes every host write. This lets input prefetch overlap pending host stores.
Fixed layer/KV ownership lets each CTA load its immutable layer addresses once
and traverse tokens without repeating the layer/KV decomposition. Independent
source/destination page-index caches reuse only the current call's full-page
mapping. Generic grids and partial layer groups retain the host-row path.
No shared-memory transpose is needed. The fixed plan uses 128 x 32 for every
request size, across all 24 original workloads. The baseline and scope are
unchanged. The engineering target is now 1.05x; this is not a measured claim.

## Experiments

The warp-input change has no GPU result. Published 1ff00883 completed four
evaluations with geometric-mean speedup 1.0272552261x, then validation 3 stopped
in a baseline-only control and test 3 did not start. That collection failed.
Those results do not measure this producer or the current v8 measurement
protocol, and do not establish an advantage over the fixed vector control.
The previously
measured 52e84ae9 source and its actual results are preserved separately under
`measured_52e84ae9/`; its 1.02204015x aggregate does not describe this source.
CPU byte/lifetime models and SM90 compilation are only local checks. Reproduce
device results by packaging this exact source and plan and running full
validation. Keep all 24 workload results, including all large transfers.
See `TMA_NOTES.md` for the pipeline, tradeoffs, references and measurement limits.
