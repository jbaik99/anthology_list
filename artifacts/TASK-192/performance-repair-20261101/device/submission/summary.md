## Submitted solution

Proposed one-token host-row gather using three 8 KiB shared buffers. Bulk source
segments arrive directly in final layer order and one bulk write emits a tile.
Buffer reuse waits for the preceding bulk source read; a full wait at exit
completes every host write. This lets input prefetch overlap pending host stores.
Fixed layer/KV ownership lets each CTA load its immutable layer addresses once
and traverse tokens without repeating the layer/KV decomposition. Independent
source/destination page-index caches reuse only the current call's full-page
mapping. Generic grids and partial layer groups retain the host-row path.
No shared-memory transpose is needed. The fixed plan uses 64 x 32 for one through
eight pages and 128 x 32 for every other request size, across all 24 original
workloads. The baseline source, task scope and target are unchanged.

## Experiments

The read-completion and metadata-reuse changes have no GPU result. Their predecessor at 3aed330 completed
four full evaluations, with two more stopped by baseline-only controls; the
three completed Gen5 evaluations had geometric-mean speedup 1.02537301x.
Those results do not measure this change or establish an advantage over the
fixed vector control under the same protocol. The previously
measured 52e84ae9 source and its actual results are preserved separately under
`measured_52e84ae9/`; its 1.02204015x aggregate does not describe this source.
CPU byte/lifetime models and SM90 compilation are only local checks. Reproduce
device results by packaging this exact source and plan and running full
validation. Keep all 24 workload results, including all large transfers.
See `TMA_NOTES.md` for the pipeline, tradeoffs, references and measurement limits.
