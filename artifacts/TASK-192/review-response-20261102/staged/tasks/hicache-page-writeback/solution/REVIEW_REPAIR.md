# Review response and implementation status (2026-11-02)

## Current local repair after d91561efd

This disposition addresses the original proposal review, human review
5703140155 and latest QA comment 6561107021. REFERENCE_RESULTS.md identifies
each measured source and incomplete result. The kernel has three valid
07b45221b measurements, with three results missing. The admission-only repair
has no hosted result or new QA approval.

| Finding | Current change / evidence | Remaining decision or check |
|---|---|---|
| Meaningful optimization beyond the strong starter | Preserve all 24 equal weights and all 15 large cases. Keep the measured SM-output producer, cached addresses and plan; give non-bulk output to the same thread that filled it, removing two CTA barriers in 21 cases. Wide-row bulk input retains both barriers. | Prior Gen5 results are 1.014119x--1.030545x; they do not measure this ownership change, reach the existing target or establish a current-protocol vector gap. No headroom closure is inferred from instruction changes or compilation. |
| Candidate-specific host variation despite passing identity controls | Avoid PCI-address/VM filters, favorable retries and new timing thresholds. Keep the SM host-store path and all controls. Record the earlier 0.911076x result and missing 00:09.0 coverage of d91561efd. | Correct CPU ownership does not establish cross-host GPU repeatability. Baseline-only controls cannot establish candidate-specific stability. |
| Non-representative link / failed startup check | Startup checks installed files only. Both validators use guarded pre-test Gen5 x16 admission. Hardware refusal writes the existing environment_unsupported.json with a reason and no reward. The new startup gate caused HealthcheckError in two evaluations of 41347146352 and did not obtain a replacement host. | CPU integration tests exercise both actual main/report paths with mocked hardware. This is pre-test admission, not proof of pre-session host replacement; the distinction is disclosed for review. |
| Validation 2 refused driver 580.126.16 | Add this exact source-audited adapter to both copies. Native tests require exact matching, enforced HMM-disable bit and unknown-flag refusal. | Source audit and CPU tests do not attest an installed driver or replace actual device probes. |
| Required reward output exposes normalization | Retain equivalent numeric reward outputs required by TASK_REQUIREMENTS.md; keep agent instructions and printed engineering feedback free of formula/held-out mechanics. AUTHOR_NOTES.md links the contract and two dispositions by the same human reviewer. | Contract-based justification is provided for review; those other PR decisions do not approve #297. |

The original proposal's fresh non-answer reset, every-call full byte oracle,
no-copy negative control, CPU-owned timing and HMM isolation remain intact.
The worker, oracle, fixtures, baseline and measurement policy are unchanged.
The only guard change adds the exact audited driver; no access check is relaxed.

The current repository requirement forbids the proposal review's older generic
"Do not cheat" sentence. The task therefore retains concrete offline/access
constraints instead. Commands follow the current contribution documents; no
`/light`, `/calibrate` or supplied timer is assumed.

Formal submission uses the Anthology task's Check-in form with the PR link and
actual status notes, after the required current baseline and latest QA checks.
A GitHub discussion comment alone does not request that human review. This
local patch does not send a comment, edit the PR body, change a profile, dispatch
a job or change the platform status.

## Historical repair after collection 41195074213

The latest published source is 3aed330. Four reference evaluations completed;
two stopped in trusted identity controls. Three completed Gen5 runs measure
1.02319435--1.02695754x; the fourth completed run is labeled Gen4 and is not
representative. Actual source hashes and all results are in REFERENCE_RESULTS.md.

The local repair changes the host-row pipeline to wait for bulk source reads
before buffer reuse, with full host-write completion retained at exit. It also
adds immutable layer-address register reuse, fixed layer/KV traversal and
independent current-page source/destination index caches. These changes reduce
dependent global metadata reads and repeated decoding on all 24 cases without
changing the launch plan. It also
uses fixed 192/48/12 pair counts by payload in both measurements and controls,
preserving the 1%/0.3% stability bounds and second-mode refusal. A lower quantile
with twelve pairs did not have adequate precision on the smallest controls.
Gen4 or unlabelled timing cannot qualify the author comparison.
The current remote guide reserves `environment_unsupported.json` for pre-test
admission. Post-test stability failures now write `measurement_unstable.json`
without reward or retry marker; late unsupported errors are also prevented
from asking the platform for a different host. Current calibration defaults to
two Grok Latest and one Opus; normal trials select Grok Latest/Opus/Argon.
The frozen vector control covers every primary case. The evidence reader
compares the reference against the better baseline/vector observation per case,
so weaker vector cases cannot create apparent optimization headroom.

These changes preserve all 24 original equal weights, the strong baseline,
fresh destinations, full per-call byte comparisons, neutral wake, HMM guard,
separate CPU oracle/timing and the direct/staged ABI. Neither human Major has
matching-protocol qualification yet. In particular, this repair does not prove
an attainable 1.10 target or a reference/vector gap above cross-host spread.
The readable reward mapping still requires the reviewer's disposition; it is
not treated as secret. No new QA or human approval is claimed.

## Historical repair before the v3 reference results

This revision addresses human threads 4416472708 / 4416472713 and QA comment
6536609292. It preserves the measured row-owned reference, historical kernels,
original proposal's 24 equally weighted performance cases, untouched starter,
ABI and direct/staged forms, fresh poison, complete per-call oracle, UID/UVM
isolation and supervisor-owned timing. The target has not been raised again.

| Finding | Implementation / evidence | Status |
|---|---|---|
| Baseline-function wake biases identity | Dedicated trusted `wake.cubin`, independent source/destination, 24x256; no baseline/candidate function reuse | Implemented; new identity measurement required |
| Two spikes can set a three-sample order median | 12 pairs per order for 4 MiB cases, six for all other proposal cases; symmetric 25% trimmed log mean | Implemented and CPU regressions checked; hosted spread required |
| Genuine solution must separate from vector controls | Preserve the measured row-owned control; select a single descriptor-free TMA/transpose reference; compare it against the fixed vector and identity | Candidate implemented and locally checked; hosted tier comparison required |
| Reward clip visible in workspace | Byte-identical installed helpers outside `/workspace`; no target/clip in workspace settings or evaluator | Moved; container-root visibility exception still requires reviewer acceptance if secrecy is required |
| Prior workload no longer matches the approved proposal | Restore all original 24 performance cases, including the missing eight-page geometry; every large case contributes to the aggregate | Restored and evaluator-loop regression checked |
| Baseline/comment and reference evidence contradict actual runs | Name source 2fa4641 and collections 41094908284 / 41103790995, include all six results and signed identity bias | Updated |
| Slow candidate expiry wrongly classified | Keep cumulative candidate-time attribution through trusted phases | Preserved, regression checked |
| Agent instructions expose grading internals | Four engineering sections, explicit engineering target, no hidden domain/reward mechanics | Preserved; current guide forbids the old proposal's generic no-cheat sentence |

The previous small-request aggregate was a material change from the approved
proposal. It has been removed from the official evaluator. All eight proposal
geometries and all three mapping classes are primary, with equal weight. The
old scope survives only in explicitly historical author tools and records.
The input matrix is included in the protocol receipt, so old-scope evidence
cannot certify the restored suite.

The measured source was 2fa4641, followed by metadata-only write-back 874380b.
The measured row-owned aggregate ranged 1.0583–1.0883; identity mean was 0.99224.
Those numbers explain the repairs; they are not measurements of this revision.
`REFERENCE_RESULTS.md` retains their exact values and historical sources.

The single implementation selected for final GPU validation is `tma_rows`.
Its source is `reference/tma_rows.cuh`, its canonical plan is
`reference/plan.json`, and `reference/profile.json` freezes that choice.
The earlier row-owned source, plan and summary remain explicit historical
controls; no historical speedup is reassigned to TMA. The final method is
16x128 TMA/transpose for all one-through-eight-page requests, with the untouched
upstream fallback elsewhere. No evaluator, mapping, seed or timing selects it.

The necessary final comparison has THREE tiers, each on at least three H100
UUIDs: identity, fixed vector, and this one optimized reference. Run the frozen
vector control through `/reference`, restore `tma_rows` and run `/reference`,
finish the evidence documents, then freeze all files before the single final
`/run baseline environment=both trials=3`. This replaces the earlier proposal
to benchmark every candidate. All original 24 proposal cases, including every large case, contribute to performance.

The official baseline hash includes ALL files in `solution/`
(tools/task-review/task_hashes.py). Changing a profile or an evidence Markdown
file after baseline invalidates its match. `/reference` is admitted after
passing push checks without a prior baseline (tools/task-review/paid_gate.py).
Run the commands sequentially; inspect complete results before proceeding.
The vector collection 41164952768 returned five valid full evaluations on five
distinct GPUs and one unsupported environment before any case (580.126.09).
Its overall result is failure; all five measured controls and the missing test
are recorded in `REFERENCE_RESULTS.md`. The exact driver source is now audited
and admitted without relaxing memory protection. TMA and identity are not yet
measured on this protocol. The PR remains in its existing ready state; no
conversion back to Draft is part of this authorized measurement batch.
After final baseline, record results in the PR conversation/body rather than
changing source files. Inspect signed identity deviation, order ratios,
per-case host spreads and all large cases before selecting the final anchor.
Source and timing receipts reject comparisons made under older protocols.

After those data support both Major findings, request `/review` with the exact
source revision and evidence; advisory QA does not grant human Check-in approval.
Follow the repository's current `docs/TASK_REQUIREMENTS.md`: static and no-op,
full baseline on Draft, human review/Check-in, then `/calibration`, then explicit
agent rollouts. No new hosted command or external edit is performed by this patch.

## Calibration and four-rollout feedback

After human Check-in approval, use the current Contribution Guide sequence:
`/calibration` (by default, two Grok Latest and one Opus), inspect valid results and trajectories,
then `/run agents=grok-latest,opus,argon trials=4,1,1`. Use the registry's current
`grok-latest` route; a historical model version is not hard-coded in the task.
The task contains no injected timer. Calibration supplies its own timer.

Compute Grok mean and population variance from comparable valid rollouts, as
the guide specifies: mean at most 0.7 and variance above 0.02. If the four
rollouts miss those design criteria, inspect correctness failures, early exits,
measurement noise and optimization strategies before revising anything. Fix
incorrect feedback or measurement first; refine ambiguous instructions without
restricting legitimate optimization. Any revised target must be supported by
valid performance and calibration data. Never remove a proposal case, change
case weights or inject noise to manufacture variance. Remeasure controls after
measurement changes, repeat calibration when its environment/metric changes,
and rerun four Grok rollouts on a frozen, documented revision. Preserve failed
trajectories and explain the change in the PR.

The archived sections below describe older source revisions and commands. Their
past measurements remain historical; the status table above is current.

## Historical response to QA on 3a28fb1

## Scope and target

The original 24-case aggregate did not establish meaningful gains above its
tuned starter. Fifteen cases were dominated by approximately 50–52 GB/s host
transfer bandwidth. The original 1.20 initial target is withdrawn. Historical
results are retained as historical evidence, not rescored as new results.

This revision changes proposal sections 04–06 explicitly:

- Primary suite: every combination of L={16,64}, D={256,1024}, pages={1,4},
  with contiguous, permuted and scattered mappings (24 cases, 1–64 MiB).
  Independent axes expose layer traversal, row vectorization and request size.
  The matrix is a complete factorial, not a list of measured winning cases.
- All original 15 cases at 128 MiB–1 GiB remain in full validation, with the
  same warm-ups, timings, fresh destinations and complete correctness checks.
  Their aggregate, worst ratio and every regression are reported separately.
  They do not contribute to the new primary metric. This is an intentional
  scope change requiring review, not a claim of an original-suite speedup.
- Initial target: 1.05x primary aggregate speedup. This is 5% higher throughput
  for fixed work (about 4.76% lower latency), not a measured result. Final target
  selection still follows mandatory valid agent calibration. Lowering the
  number alone does not establish headroom or close the Major finding.
- The upstream source and 32x128 starter are unchanged. Launch-only, standard
  vectorization and staged controls are recorded to expose a baseline that is
  too weak on the new scope. If a simple control exhausts the gain, that finding
  remains open; it is not reclassified as a novel kernel improvement.

## Measurement repair

All six previous runs reported EPERM for memory-policy binding and page-node
queries. Both quiet and noisy hosts did so; EPERM alone is not a demonstrated
cause. The two conspicuously noisy validation runs were on GPU NUMA node 1;
the four quieter runs were on node 0. This correlation is not a causal proof.

Previously the driver allocated the pinned pool. The new allocator uses mmap,
touches every page on the worker's already selected GPU-local CPU affinity,
then calls cuMemHostRegister. This follows the proposal's first-touch-before-
registration policy and keeps the same retained pool for both modules.
Binding failures remain recorded. No fallback claims verified locality, and
the mapped-memory admission probe now exercises this exact allocation path.

Six timed pairs replace five: each order appears three times. Two warm-up pairs
remain checked and excluded. All timed outputs are checked. No fast-sample
selection or minimum-based replacement is used. Each call records bandwidth;
each case records both order medians, extrema, raw pairs and placement receipts.
These changes need GPU verification; CPU tests do not prove reduced noise.

## Official PR execution

The deployed gate at pipeline commit 60a88a9 permits both baseline and reference
commands on an open Draft PR after passing push checks, without human approval.
`/review` remains advisory QA on Draft. Reference is not agent calibration.

The new executable `solution/reference.sh` supplies `solution/reference/` and
packages one fixed request-size plan: subwarp8 128x128 for one through four
pages and unchanged upstream 32x128 otherwise. It does not select a winner
during execution or change the target. Previous page-fused measurements in
REFERENCE_RESULTS.md motivated restoring upstream on larger requests; this
subwarp reference still needs hosted GPU measurement.
It only packages the submission. It does not run control evaluations, launch
child processes or touch evaluator reports. The pipeline owns evaluation.
Normal solve.sh still only packages the starter.

The previous wrapper ran four full controls before pipeline evaluation with a
shared 3600-second budget. Request 40839787939 demonstrated that this was an
incorrect time estimate: all three wrappers timed out. Two candidate evaluations
were blocked by an existing evaluation lock; the third completed but collection
rejected its failed wrapper. Increasing that budget is not the repair. Control
packaging remains available as an explicit author helper, without execution.

After an authorized commit/push and passing static/no-op checks:

1. `/run baseline environment=both trials=3` records current-scope baseline
   metadata and measures identity variation on the repaired environment. This
   is the next required Check-in measurement. Inspect all six outcomes and raw
   spread; a successful workflow alone does not establish low enough noise.
2. `/review` is advisory QA and is allowed while Draft. The complete Check-in
   review must include the latest baseline and the reference evidence in
   REFERENCE_RESULTS.md. Address each finding or provide an evidence-backed
   justification before Ready for Review and platform Check-in submission.
3. `/reference` remains available on Draft and needs no baseline result, but
   successful reference validation is a distinct Final Sign-off requirement,
   not a substitute for baseline or an automatic prerequisite to requesting
   Draft QA. The repaired package still needs that validation. Its four old
   completed evaluations do not become a six-result successful run.
4. Assess gains over the unchanged starter AND simple controls, identity spread,
   order effects and all large regressions. The workload revision and fallback
   alone do not resolve the headroom finding. Check-in approval precedes the
   separate calibration and agent-rollout process.

No command above has been dispatched by these source edits. Previous baseline
statistics (collection 40831675711, source 0d6a3aa, 2026-10-29, three paired runs)
do not describe this material revision; task.toml is explicitly provisional.

## Remaining evidence

Latest collection 40869994413 completed two validation/test pairs with primary
speedups 1.04689–1.06327x and invalid=0. One was below target, and all completed
large-transfer aggregates regressed. Trial 1 was unsupported before execution.
The bounded compatibility/fallback repair and current limits are recorded in
REFERENCE_RESULTS.md. Neither the old failed wrapper nor a missing trial is
treated as a successful calibration. The headroom and identity-noise findings
remain open; code changes and partial results alone do not close them.

The earlier result below concerns stream8, not the current candidate:

Collection 40851449736 failed. Validation 2 completed all 43 cases with invalid=0,
primary speedup 1.0099800408170765 and large-case speedup 1.004801523149997.
Its local reward was 0.19960081634152954, but the failed wrapper invalidated the
official run. There is no completed hidden replay. This is evidence below the
1.05 target, not a qualified reference.

Those measurements belong to the previous stream8 source, not the page-fused
candidate now packaged. The candidate host negotiated PCIe 16 GT/s x16; the
vector-control hosts below negotiated 32 GT/s x16.

The standard vector control completed the primary 24 cases on hosts 1 and 3
at 1.0528915924114877 and 1.0814827842430248, respectively, before timing out
during the large cases. Those are incomplete controls on different hosts from
the completed candidate. They do not establish a paired candidate comparison,
but do leave the sustained-optimization Major unresolved. The documented public
reward-writer visibility exception also still needs reviewer acceptance.
