## Submitted solution

Gather host-order tiles into two 16 KiB shared buffers with four cooperating
warps. Overlap the next input fill with current output. Write host memory using
coalesced SM vector stores, retaining TMA only for wide local GPU input. Cache
current-request layer bases and page mappings. Each non-bulk producer drains
only its own vectors after its input wait, avoiding CTA-wide synchronization.
Wide-row bulk input retains its publication and reuse barriers. The fixed
launch is 256 x 128.
All original 24 geometries/mappings use this implementation; the starter,
workload weights, target and exact-copy contract are unchanged.

## Experiments

CPU byte/ownership tests and SM90 compilation are development checks, not GPU
performance. The previous 32 KiB TMA-output implementation completed four Gen5
runs around 1.022x but regressed to 0.911076x on Test 3. That regression remains
part of the record. It does not measure this cooperative SM-output source.
The subsequent d91561efd SM-output source measured 1.014119x--1.030545x on
three Gen5 evaluations. The current ownership change has no hosted speedup
claim. See TMA_NOTES.md for synchronization, risks and design references.
