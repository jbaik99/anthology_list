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
three Gen5 evaluations. The ownership change measured 1.021875x--1.032929x in three completed
evaluations at 07b45221b; all 24 cases improved in each, but three paired
results are missing after startup healthcheck failures. The collection remains
failure. The following 8817daae2 identity collection completed five evaluations
and stopped Test 3 in a trusted baseline-only second-mode check. The current
completion-wait repair preserves the kernel and plan, polls both work streams
and retains final context synchronization inside timing. It has no hosted
measurement; older timings do not qualify its new timing protocol. See
TMA_NOTES.md for synchronization, risks and references.
