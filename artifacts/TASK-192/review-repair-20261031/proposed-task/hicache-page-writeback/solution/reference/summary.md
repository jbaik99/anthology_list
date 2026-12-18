## Submitted solution

Proposed one-token host-row gather using three 8 KiB shared buffers. Bulk source
segments arrive directly in final layer order and one bulk write emits a tile.
No shared-memory transpose is needed. The fixed plan uses 64 x 32 for one through
eight pages and 128 x 32 for every other request size, across all 24 original
workloads. The baseline source, task scope and target are unchanged.

## Experiments

This source has no GPU correctness or performance result. The previously
measured 52e84ae9 source and its actual results are preserved separately under
`measured_52e84ae9/`; its 1.02204015x aggregate does not describe this source.
CPU byte/lifetime models and SM90 compilation are only local checks. Reproduce
device results by packaging this exact source and plan and running full
validation. Keep all 24 workload results, including all large transfers.
See `TMA_NOTES.md` for the pipeline, tradeoffs, references and measurement limits.
