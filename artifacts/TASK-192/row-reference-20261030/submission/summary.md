## Experiments

The historical token-owned subwarp8 reference measured 1.0722–1.0814x in
five valid hosted evaluations at source 68bdc766 and the old 1.05 target.
Its sixth evaluation failed driver admission before execution. A simple vector
control previously measured 1.0529/1.0815x on different hosts; these results
are not a same-host comparison and do not establish headroom.

The current row-owned reference has compiled for SM90 and passed CPU full-byte
indexing checks. Its GPU latency has not been measured. Historical measurements
above describe the old kernel, not this revision. The provisional target is
1.10x; attainment and separation from simple vectorization require hosted data.

## Submitted solution

For one through four pages, each sixteen-lane subgroup owns one token/layer row.
Adjacent subgroups cover adjacent layers. This exposes layers concurrently
rather than serializing all layers inside a token-owned subgroup. At the fixed
128-block, 128-thread launch, a one-page, 16-layer request assigns work to 128
blocks, versus four with the old token-owned subgroup decomposition. This is
a work-assignment count, not a measured speedup.

For common layer counts the grid stride preserves each subgroup's layer.
The kernel hoists source-layer pointers and layer destination offsets outside
the token loop. Common row widths specialize address arithmetic; generic
widths/layers use the same complete-copy operation. K/V vectors are loaded in
bounded groups before their 128-bit stores. The design uses the documented
CUDA thread hierarchy and PTX vector load/store operations:
https://docs.nvidia.com/cuda/parallel-thread-execution/

The existing request-size policy is retained: zero pages and requests of five
or more pages use the unchanged upstream kernel and 32x128 launch. This
preserves the large-transfer path after prior row-layout candidates regressed.
All layers, widths and mapping modes use the same policy; it reads no fixture
identity, timing, evaluation domain or data values to choose an algorithm.
The historical token-owned reference remains a separate frozen comparison.

Packaging performs no evaluation, control sweep, target update or report write.
Use the supplied full validation on this exact package. A complete comparison
must retain all 24 primary cases, all 15 large-transfer diagnostics, identity,
the fixed vector control and the historical reference, including regressions.
