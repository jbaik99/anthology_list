# Preserve the measured warp-gather path

## Evidence and the comparison mistake

The 83679cd report measured three scattered cases on an H100 PCIe Gen4 ×16.
Request run: 40708872873; collection run: 40713495099.
Its source report SHA-256 and exact original plans are frozen in
`../provenance/staged_warp_83679cd.json`.

| Geometry L/D/pages | Two-slot ordinary D2H | Two-slot batch D2H |
|---|---:|---:|
| 16/256/4 | 0.971862x | 0.959685x |
| 32/1024/16 | 1.045172x | 1.063819x |
| 64/1024/64 | 1.068990x | 1.077648x |
| Three-case geometric mean | 1.027832x | 1.032344x |

The remembered 7–8% gain exists. It is the large-case batch result; the same
warp-gather kernel with ordinary D2H gained 6.90% there. It was not independently
confirmed across the complete 24-case matrix. The later e8c0e2d8 comparison ran
on Gen5 and cannot establish a code regression by comparing absolute times to
this Gen4 result.

The e8c0e2d8 staged profiles used flat `gather`, omitting `gather_warp` despite
retaining its unchanged source. That was a comparison omission, not a reviewer
requirement. The latest review's strong baseline, original runtime scope and
correctness requirements are compatible with ordinary-D2H warp gathering.
The original kernel is now a frozen control; new implementations must use a
separate entrypoint rather than overwrite it. A CPU test checks its exact hash,
launch, slot count and resolved chunk size against the historical plans.

## Implemented correction

- Restore one/two-slot warp-gather and add the page-reuse gather to the adaptive
  comparison, still capped at twelve profiles. These replace three 128-block
  direct-method launch variants.
- Add `--comparison recovery`: identity, the obvious 128-bit vector copy,
  the historical token-owned subwarp8, the submitted layer/row-owned reference,
  historical two-slot warp gathering, and the shared pipeline are fixed before
  measurement and used on all 24 primary cases. The row-owned reference keeps
  its pre-existing one-through-four-page rule and large-request starter fallback;
  no measured winner rule is generated.
- Each profile gets two warmups/four pairs, then two warmups/six pairs in fresh
  contexts with independent inputs. Within a pass, profiles share the inputs
  and worker context. Alternation, destination reset and complete checking remain.
- The six primary cases that overlap the original proposal and the remaining
  eighteen proposal cases are all visible. Each extra case receives one checked
  pair per fixed profile as a large-transfer diagnostic; these observations do
  not enter the revised task metric or select a winner.
- Record both matrices, every method's ratio to the same-host vector control,
  identity noise and per-case changes. Do not substitute
  baseline timings for regressions, silently discard invalid profiles, or call
  a completed comparison qualification. No submission or reward is produced.
- Preserve the strong 32×128 upstream starter, all 24 cases, scratch limit,
  HMM admission, supervisor-owned timer/reference and negative controls.

The fixed comparison is author tooling, separate from the official baseline.
Its same-host vector comparison and a repeat on another host are necessary
before claiming that the task has performance headroom beyond simple methods.
No additional experiment has been dispatched.

## Implemented page-gather improvement

`gather_page.cuh` implements `gather_page_reuse` as a separate entrypoint. Each
CTA owns a page/layer tile and reuses its source-page mapping and K/V layer bases
across all 64 tokens. Four independent K/V vector loads precede stores. The
scratch layout remains request ordered. Common dimensions specialize address
arithmetic; generic dimensions use the same algorithm. The historical kernel is
unchanged and remains a direct control at the same launch, chunk and slot settings.

Actual-source CPU checks cover generic and specialized shapes, duplicate sources,
partial/nonzero chunks, empty inputs, idle CTAs, vector tails and all output,
guard, source and mapping bytes. SM90 assembly uses 56 registers with no spill,
shared memory or barriers. No GPU speedup is claimed. Complete-call gains can
be small if host transfer dominates the gather work.

The fixed comparison first distinguishes three actionable outcomes:

1. Warp-gather gains persist: compare the separate page-gather implementation
   against it, retaining direct alternatives for geometries where staging
   loses; freeze any geometry-based policy before independent confirmation.
2. Direct methods gain consistently and warp-gather loses: retain the old
   control, develop the winning direct memory-access method, and document the
   host distinction instead of asserting that staging is universally faster.
3. A fixed profile reverses substantially between passes again: resolve input,
   context or execution-history sensitivity with frozen profiles and per-case
   evidence before treating any screened winner as an improved submission.

The proposal's 1.20x is a provisional engineering prior, not a mandatory author
qualification threshold. The author assessment reports it separately; measured
headroom beyond noise/simple methods remains necessary evidence. Final target
selection follows valid calibration. Optimization should maximize repeatable
performance, not stop at 1.20x.

## Submission route

The official baseline runs the starter by repository contract; it cannot
establish improvement beyond vectorization. Keep the PR Draft until the fixed
same-host comparison and a second-host repeat establish a target that separates
the genuine optimization from the vector control and identity noise. Then run
the official baseline and reference on that frozen task revision before
requesting check-in review. A completed author comparison alone is not approval.
