# Completed transfer experiments and current replacement

The aebc122 experiment completed on H100, PCIe Gen5 ×16, driver 580.105.08.
Request: 40726915782. Artifact collection: 40735478737, artifact 12837425918.
Archive SHA-256: 8890adf3428b221f46f3cbd3a4995427bfa6856774132f5049ecf50722dcf4c6.
The author report retained 809 checked pairs; elapsed time was 2230.1359 seconds.

| Candidate | 24-case screening geometric mean |
|---|---:|
| batch_reference | 0.927184x |
| batch_overlap | 0.928057x |
| copy_2d | 0.401958x |
| tiles_16m | 0.863552x |
| ordered_16m | 0.857163x |
| ordered_64m | 0.861840x |
| ordered_128m | 0.857771x |

Every candidate lost on every screened case. The confirmation selected baseline
for both simple and optimized labels, giving 0.996712x for that comparison.
Identity aggregate was 1.004711x; the largest order-median deviation was 6.932%.
This did not establish an improved submission or the target. All 35 correctness
edges passed and five negative controls were rejected. Failure was performance
and noise, not an exhausted budget or a hidden exception.

Reducing a 1 GiB permuted transfer from roughly 126–128 descriptors to 16 did
not improve end-to-end time: batch reference was 22.073 ms and sorted staging
22.129 ms versus about 20.61 ms for direct. Descriptor count is diagnostic, not
a performance metric or proof that PCIe throughput will improve.

The trusted copy_2d, sorted destination and batch extensions are removed from
the submitted runtime. Original implementations and exact results remain tied
to aebc122; historical code must not be run against the revised two-form runtime.
The current transfer_probe.py compares device-code candidates through the original
interfaces. It stops if no new method improves, and writes only its requested
output directory. It never overwrites the official submission or summary.

The page-stream and shared-pipeline methods are described in
[DIRECT_METHODS.md](DIRECT_METHODS.md). Their e8c0e2d8 experiment subsequently
completed on PCIe Gen5 ×16, driver 595.91.07, with 1,484 successful checked pairs
in 4,081.56 seconds. Its independent selected aggregate was 0.913851x; all 53
correctness edges passed and five negative controls were rejected. The best
single screen was stream8 at 32×128 (1.037460x), but it was not independently
confirmed on all cases. The unchanged selected recipes exhibited large phase
reversals, whose cause is not isolated by the logs.

That experiment mistakenly omitted the historical optimized `gather_warp`
staging path while keeping only flat `gather` staging. The previous 83679cd
three-case Gen4 screen had measured 1.077648x with batch and 1.068990x with ordinary
D2H on the large scattered geometry. These are partial-screen observations, not
full-matrix confirmed gains. The unchanged kernel and ordinary one/two-slot
plans are restored; the removed batch runtime extension is not required for
the ordinary-D2H path. See [RECOVERY.md](RECOVERY.md) for the frozen comparison.
