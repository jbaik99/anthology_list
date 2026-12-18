## Experiments

The previous stream8 submission measured 1.009980x (invalid=0) in the sole
completed candidate validation of request 40839787939. Its host used PCIe
16 GT/s x16. The standard vector control on two different 32 GT/s x16 hosts
completed the primary cases at 1.052892x and 1.081483x, but not the full suite.
Those are not direct same-host comparisons, and are not results for this source.

The new page-fused candidate has CPU correctness and SM90 compilation checks;
its GPU performance is unmeasured. The full derivation and source references
are in the author's comparator/PAGE_FUSED.md. The entrypoint only packages this
fixed submission; the pipeline performs validation without nested control runs.

## Submitted solution

CTAs partition pages into disjoint lane-contiguous vector streams. K and V
share page mapping and address calculations. When a stream steps by whole
destination tokens, source layer pointers and row decoding are invariant and
move outside the element loop. Other inputs use the general decoder. Common
dimensions specialize arithmetic; generic dimensions remain supported.

One global 128x256 launch applies to every geometry and mapping, including
large transfers. Each thread holds one 128-bit K value and one V value at a
time; no scratch, atomics or barriers are needed. The starter, full-output
checks, target and complete-call clock are unchanged.
