# Reference evidence

Evidence is frozen before publication of the completion repair based on
8817daae2. Later official results belong in the PR/evidence ledger; they are not
claimed here. Do not edit solution evidence files solely to append run results
after baseline, because the baseline identity includes the solution tree.

## Current paired-statistic repair

The proposed timing protocol is `trusted-order-paired-median-v12`, documented in
PAIRED_MEDIAN_REPAIR.md. It retains the existing GPU sources, launch plans,
workloads and protections. Earlier timing records remain historical evidence;
none qualifies this protocol, and no new headroom claim is made here.

## Historical completion repair after 8817daae2

The CUDA submission, plan and strong baseline are unchanged. The local change
polls both work streams before the existing final context synchronization;
that barrier remains inside the supervisor's timing interval. It records the
actual context scheduling flags but adds no hardware/host selection rule.
The new timing receipt is trusted-order-quantile-v9-completion-poll and binds
completion.h. No hosted result measures this timing protocol. No older result
below is relabeled as its baseline or reference qualification.

[Baseline collection 41377432464](https://github.com/anthology-research/inference-optimization-1/actions/runs/41377432464)
measured 8817daae2 on the previous v8 protocol. Validation 1/2/3 and Test 1/2
completed with speedups 1.0002764331, 1.0000105677, 0.9994554876, 0.9997992354
and 0.9998110882 respectively. Test 3 stopped at the trusted before-control
for L=16,D=1024,pages=4,contiguous after seven cases. Both slots recorded
42/192 calls in a slow latency band: normal medians about 0.353 ms versus
slow medians 3.260/3.210 ms. The guard correctly wrote measurement_unstable.json
and no reward. Test 1 also had 37/192 and 32/192 slow calls at that control.
The five valid outcomes are not a completed six-result baseline.

Archive 13111323107 SHA256:
619d4abead79468a19ef54aea43ed55c37cded631c77ce305502bdc2730f207e.
The stripped trusted control in author_checks/fixtures/baseline-mode-8817.json
preserves its raw orders/timings and source identity without inputs or answers.
The regression requires that the same data still be refused; no threshold,
normalization, case weight, output check or retry rule was loosened.

CUDA already requests SCHED_SPIN. The retained record does not identify
cuCtxSynchronize as the stall's cause. The completion change is an implementation
repair for hosted validation, not evidence that the observed mode is gone.

## Historical admission repair after the 07b45221b result

The kernel, fixed plan, strong baseline, all 24 equal weights and all fifteen
large cases are unchanged from 07b45221b. Collection 41347146352 completed
Validation 2 at 1.0218750478x, Validation 3 at 1.0252619044x and Test 3 at
1.0329291039x. Each completed evaluation improved all 24 cases and passed all
fourteen controls. Validation 1 and Test 2 ended at the added healthcheck;
Test 1 did not start. The collection is failure and the missing results remain
missing. Its artifact 13099782816 SHA256 is
6962fd5e246230ee2b73097100789b799c1558854a4c6b0abc8b4d560b5379c7.

The repair removes GPU/link discovery from startup health, makes public
validation enforce the same guarded Gen5 x16 admission as protected evaluation,
and retains hardware-refusal reasons in the existing pre-test report path.
That admission-only repair was measured by the later 8817daae2 baseline above.
It did not enlarge the measured 2.19--3.29 percent optimization range or close
the headroom finding. The previous
sections below retain the source revisions they describe.

## Historical ownership repair before its 07b45221b collection

The active implementation is the cooperative SM-output pipeline documented in
`reference/TMA_NOTES.md`. Its stable entry name remains `direct_tma_rows`, with
a fixed 256x128 plan and two 16 KiB buffers. All 24 original cases retain equal
weight and the strong starter is unchanged. The three completed 07b45221b evaluations above measure this source under v8;
they are not a complete collection. CPU/static/compilation results are not
speedup evidence.

The local revision after d91561efd keeps the measured input producers and cached
addresses, assigns each non-bulk output vector to its own producer, and removes
the two CTA barriers from that path. Wide-row bulk input keeps both barriers.
The 47-scenario CPU byte test includes independent thread progress and negative
controls. Compilation and ownership checks do not measure GPU improvement.

## Completed results at d91561efd

[Collection 41328001336](https://github.com/anthology-research/inference-optimization-1/actions/runs/41328001336)
measures the SM-output source BEFORE the current ownership change. It is an
incomplete collection, not a successful six-result qualification.

| Evaluation | Speedup | Status |
|---|---:|---|
| Validation 1 | 1.0077778816x | valid output; Gen4 x16, non-representative timing |
| Test 1 | 1.0305452537x | valid; Gen5 x16 |
| Validation 2 | missing | unaudited driver 580.126.16; no cases executed |
| Test 2 | missing | did not start after Validation 2 failed |
| Validation 3 | 1.0141186377x | valid; Gen5 x16 |
| Test 3 | 1.0266462440x | valid; Gen5 x16 |

All four completed evaluations passed the output checks and fourteen identity
controls. Their submission SHA256 is
`b32518e7992a2fe8349ebf77f66779e4eb73257f951913d29418b50e297085db`;
the protocol receipt is
`0a8a645b9fb63e6b188e2ee1586526d47d36bfab3d4f3e22f6dc5b98ce233d5a`.
Artifact 13091594513 has archive SHA256
`1ce11d6fe19196ea499c9ad6fdc497f24a4326fdd157b3099f8a6b4ae016059c`.

The completed Gen5 range is 1.014119x--1.030545x. Validation and test also use
different input buckets, so that range cannot isolate the host effect. These
results do not cover the earlier regressing 00:09.0 host class, do not establish
attainability of the existing 1.05x target, and do not separate the advanced
implementation from simple vectorization under the current protocol. The new
driver adapter addresses the exact admission failure, not these performance
limitations. The local source has a different submission hash; none of these
numbers is attributed to it.

## Completed af936cb collection

[Collection 41307730451](https://github.com/anthology-research/inference-optimization-1/actions/runs/41307730451)
completed all six evaluations of the PREVIOUS single-buffer, TMA-output source.

| Evaluation | Speedup | Status |
|---|---:|---|
| Validation 1 | 1.0062227485x | valid; Gen4 x16, timing non-representative |
| Test 1 | 1.0231981705x | valid; Gen5 x16 |
| Validation 2 | 1.0221669411x | valid; Gen5 x16 |
| Test 2 | 1.0225770939x | valid; Gen5 x16 |
| Validation 3 | 1.0211600313x | valid; Gen5 x16 |
| Test 3 | 0.9110760552x | valid; Gen5 x16, all 24 cases regressed |

All use submission hash `0762d0797cf70d02a0e490c12d7571df28080fd9c3ff6ffe1bc62bdec79ecbfd`
and timing receipt `55441911531c09e0b3cf0c0fba9f5c3527cb0b2f6b6208d429fc873a430f9d71`.
Test 3's fourteen identity controls passed (aggregate 0.9999302225x). Its warp
input cases aggregate to 0.9147193x and bulk input cases to 0.8859764x. Neither
host exclusion nor dropping this valid zero is justified by these results.

The original workflow artifact retains all six details.json files, although
the QA evidence view reported that they were unavailable. Artifact 13084031911
(reference-runs, SHA256
`ca99682e7880f2d9e847123add81f6622c2dee1f4fa940c8cd3d6d2c5ef1ea3b`).
contains them. Test 3 is at
`run-3/harbor-test-output/41293436398-reference-test-3/calibration-test-task__wtfBaRE/verifier/details.json`.
Its per-case results are available without an additional GPU run. Clarifying
the available evidence does not dismiss either performance Major.


Test 3 per-geometry geometric mean across all three mapping modes:

| L/D/pages | Speedup |
|---|---:|
| 16/256/4 | 0.973091x |
| 16/1024/4 | 0.891129x |
| 32/256/8 | 0.975937x |
| 32/1024/16 | 0.874818x |
| 64/512/16 | 0.900452x |
| 16/2048/64 | 0.885976x |
| 64/1024/32 | 0.893978x |
| 64/1024/64 | 0.899071x |

The same-protocol fixed-vector/launch-control separation required by the human
review is still absent. This repair changes no target and claims no qualification
of the optimization range. Historical results below keep their original status.

## Historical result: 1ff00883

[Collection 41213690382](https://github.com/anthology-research/inference-optimization-1/actions/runs/41213690382)
failed. Validation 1/test 1/validation 2/test 2 completed at
1.0257565506601791x, 1.025969045671445x, 1.0286892638408405x and
1.0286098365766525x. Their geometric mean is 1.0272552260578185x.
Validation 3 stopped after thirteen cases when the independent L32/D256/pages8
after-control measured 1.0104389802383467x, outside the fixed one-percent bound.
Test 3 did not start. Missing evaluations remain missing; the four-result mean
is a partial diagnostic, not a successful collection. These measurements use
the previous producer and v4 timing, not the current source.

## Historical result: 3aed330

[Collection 41195074213](https://github.com/anthology-research/inference-optimization-1/actions/runs/41195074213)
failed: four evaluations completed and two stopped after seven cases, in the
after-control for L16/D256/pages4. The missing tests remain missing.

| Evaluation | Speedup | Link / status |
|---|---:|---|
| Validation 1 | 1.0269575377770728 | Gen5 x16, valid |
| Test 1 | 1.0259708601739832 | Gen5 x16, valid |
| Validation 2 | 1.0231943549944247 | Gen5 x16, valid |
| Test 2 | missing | Control 0.986195684566833; refused |
| Validation 3 | 1.0097124295758415 | Gen4 x16, non-representative |
| Test 3 | missing | Control 1.011892864513167; refused |

The three completed Gen5 results have geometric mean 1.0253730126190737x;
small-case mean 1.0451145140754452x and large-case mean 1.0137075592511493x.
Including the labeled Gen4 result gives 1.0214352413627052x across four valid
evaluations. Neither aggregate is a complete six-result qualification.
The submission SHA256 is
`af227b1709b5d1463d6133a3cb54676d8ea29a0294af9bab784a755c9695ed32`.

## Historical v4 repair

The reference uses `cp.async.bulk.wait_group.read 1` before shared-buffer reuse
and preserves the full `wait_group 0` at exit. A two-stage CPU ownership model
separates source capture from host write completion and rejects omitted waits.
This is a kernel change, not a claim that existing results measure it.
That source also caches a CTA's immutable layer addresses in unrolled
registers, hoists fixed layer/KV ownership out of token traversal, and caches
current source/destination page indices separately. All 24 original cases use
this path with the unchanged launch plan. Generic dimensions/grids remain
supported. SM90 compilation uses 39 registers, unchanged 24,600-byte shared
memory and no spills. Operation-count reductions and compiler checks are not
GPU speedup evidence; the matching-protocol vector comparison remains required.

Twelve-pair baseline controls have wide sampling uncertainty, especially at
4 MiB: order-stratified paired-bootstrap 95% intervals had median width 4.55
percentage points across twelve such controls, and none lay entirely in
0.99--1.01. Both failed controls' intervals include unity; that diagnostic alone
does not establish that either host is stable. Their recorded failures are kept.
The fixed v4 policy uses 192 pairs up to 4 MiB, 48 up to 32 MiB, and 12 above
32 MiB in both candidate measurements and independent baseline-only controls.
It changes neither the percentile nor any stability threshold. Every call is
reset and fully checked, with all raw samples retained and no passing retry.
Under the current remote guide, only pre-test admission requests a fresh host.
New post-test stability failures write `measurement_unstable.json` and no reward
or retry marker. The historical v3 marker/status records above remain unchanged.

The original 24 equal weights, all fifteen large cases, upstream baseline,
neutral wake, oracle, HMM isolation and target remain unchanged. No fixed-vector
or full identity collection qualified v4. Both human Major findings therefore
still require matching-protocol evidence; the prior vector/TMA gap is not
relabelled as evidence for this revision. The 1.10 target remains a separate
unresolved attainability issue, not a demonstrated gain from this repair.
The v4 fixed vector control now executes `direct_vector` on all 24 cases, rather
than retaining the old large-case baseline fallback. Author evidence also
reports each case's conservative gap against the best observed baseline or
vector result, so a regressing vector cannot inflate the advanced-kernel gap.
Neither comparison changes the actual workload aggregate or reward mapping.

## Historical measurement revision after 83fad76

The official collection 41182458192 ran three validation environments. Each
stopped in the first 16/256/4 baseline-only control before submitted execution;
the hidden runs did not start. All six published rewards are missing. This is
not a candidate performance result. The submitted source compiled, but no GPU
latency claim for the host-row kernel follows from those controls.

The v2 raw log-IQR cutoff rejected ordinary 7–18% per-call jitter without a
second mode: the control with aggregate 1.00007388 was rejected solely for IQR.
The v3 statistic follows the latest QA's lower-quantile option: the ratio of each
module's fixed 25th-percentile complete-call latency over balanced orders. Every
raw sample remains checked and recorded. The one-percent per-control bias,
0.3-percent complete-control aggregate and >20% of calls above 1.5x minimum
limits remain unchanged. Per-call log IQR is reported rather than treated as
uncertainty of the aggregate. Percentile and thresholds never depend on a
submitted implementation's achieved speedup.

Baseline-only replay gives per-control ratios 1.0013813, 1.0081248 and 1.0066928
for those three small controls. This is a retrospective regression check, not
new GPU execution or qualification. Replaying the earlier large identical-code
episodes still refuses the two affected evaluations. The old official results
are not rescored, relabeled or used to qualify v3. Fresh matching-protocol
identity/vector/reference evidence and an attainable anchor are still required.

## Historical v3 proposal before its official result

This local measurement revision is based on published 83fad76. Its device
source and plan are unchanged; collection 41182458192 compiled them but did not
execute them. The v3 measurement changes have not been committed or dispatched. It preserves the original 24 equally weighted performance cases,
all fifteen large transfers, the original baseline and target. Its host-row TMA
path handles every case; public request size selects 64x32 for pages 1..8 and
128x32 otherwise. The earlier TMA source and plan are retained under
`reference/measured_52e84ae9/`, rather than overwritten as measurement evidence.

Independent baseline-only controls bracket each measured geometry and change
the receipt to `trusted-identity-quantile-v3`. The accepted neutral wake remains
unchanged. The withdrawn 160-batch preparation and GPU diagnostic timestamps
are not part of this proposal. The guard's hosted behavior remains unmeasured. No old v1 result qualifies
this revision. The isolated CPU supervisor still owns the accepted timing and
pristine answers; all outputs and all raw timings remain checked and recorded.

## Actual completed measurements of the previous source

The vector collection
[41164952768](https://github.com/anthology-research/inference-optimization-1/actions/runs/41164952768)
contains five valid full evaluations on five GPUs and one unsupported-driver
admission failure before any case. Its valid-result geometric mean is
**1.019128417607812x**, range **1.0110187835708073–1.022705442401656x**.
The missing result remains missing; the collection result is failure.

The TMA collection on source `52e84ae9`,
[41171540784](https://github.com/anthology-research/inference-optimization-1/actions/runs/41171540784),
contains six valid full evaluations on five GPUs. Its speedups are:

| Trial | Validation | Test |
|---|---:|---:|
| 1 | 1.019361553261386 | 1.0326143878602014 |
| 2 | 1.019913728356061 | 1.0202390186621229 |
| 3 | 1.0189662082155155 | 1.0212126210084274 |

The geometric mean is **1.0220401504462084x**, with sample standard deviation
**0.005232366818125312**. Its minimum is below the vector maximum. The measured
advantage over the vector aggregate is about **0.29 percentage points**, with
cross-host ranges overlapping. This does not establish the headroom Major.

Both source modules use the same upstream kernel on the fifteen large cases.
Nevertheless the per-case ratios include approximately **0.7823–1.6353x**.
For example test 2's 32/1024/16 permuted case has order medians **2.1018253**
and **1.0129564**, inconsistent with a dependable identical-kernel comparison.
These samples are retained; they are not discarded or attributed to a proven
clock, provider or CPU cause. This does not establish the timing Major.

Both collections use timing receipt
`781204b9f62557e0a64a8fcf696e330263371b2dc1d3e3bee466b63ca998a517`.
The TMA submission receipt is
`e22e37a45210d24206d55970e953b84dd87d73a7a9eb70af0ce0ae8ff7bd37b3`.
Neither collection measures the new host-row source or proposed v2 preparation.
Current baseline metadata remains provisional. No final baseline or new QA
request is claimed by this local package.

## Archived notes from earlier revisions

Everything below is preserved historical text. Words such as "current", "next"
and "unmeasured" in that archive refer to their original revision, not this
proposal. Completed v1 TMA results and the present status are stated above.

# Reference measurements and current protocol

## Historical scope restoration at 52e84ae9

All original 24 proposal cases contribute equally to the primary metric,
including the fifteen 128 MiB–1 GiB transfers. The missing `(32,256,8)`
geometry and all three mappings are restored. Full evaluation has 24 performance
cases and four correctness edges. There is no advisory-only performance tier.
The TMA reference and fixed vector control use the public interval pages 1–8;
the upstream fallback starts at nine pages. This covers the proposal's three
small geometries without choosing individual measured winners.

Earlier collections used the superseded small-request matrix: they cover only
21 of the original 24 proposal cases. They cannot supply a complete current
aggregate, target qualification or baseline metadata. No missing result is
filled in or extrapolated. Current baseline fields are provisional pending a
fresh official collection on the restored suite.


## Historical official measurements on the superseded small-request suite

Source **2fa4641dd340d866c671189298fc7e426f1d4c8d**; bot write-back
**874380b68873cd7aaa225fd0b46826e97feda3d7** changed only baseline statistics.
The row-owned submission SHA-256 was
`a03ee7ac2fd6e86387738d544f67fc6ce8190c92b513dce92d4d579bc92f2486`.
These runs used the prior baseline-function wake and six timed pairs. They are
historical measurements, not validation of the dedicated-wake protocol below.

Identity collection [41094908284](https://github.com/anthology-research/inference-optimization-1/actions/runs/41094908284)
completed all six evaluations with `invalid=0` on six distinct physical GPUs.

| Trial | Validation speedup | Test speedup |
|---|---:|---:|
| 1 | 0.9957537280 | 0.9942930186 |
| 2 | 1.0004578719 | 0.9913365754 |
| 3 | 0.9800037073 | 0.9916021284 |

Reward mean/sample std were validation **0.001526239588 / 0.002643524510**
and test **0 / 0**. The unclipped six-result speedup mean was **0.99224117**:
zero reward did not establish unbiased timing. Per-run median first/second
ratios were 1.00773, 1.00217, 0.99863, 1.00818, 1.00388 and 1.00386.

Row-owned reference collection [41103790995](https://github.com/anthology-research/inference-optimization-1/actions/runs/41103790995)
completed all six evaluations with `invalid=0`, 24 primary cases, 15 mandatory
large cases and four edge cases each.

| Trial / environment | Speedup | Reward |
|---|---:|---:|
| 1 / validation | 1.0882607032 | 0.8826070317 |
| 1 / test | 1.0718180883 | 0.7181808832 |
| 2 / validation | 1.0583123439 | 0.5831234387 |
| 2 / test | 1.0688233523 | 0.6882335232 |
| 3 / validation | 1.0697450768 | 0.6974507676 |
| 3 / test | 1.0859189592 | 0.8591895919 |

The six-result speedup geometric mean was **1.07376338**. The large-transfer
geometric mean across all runs was **0.99991593**, using the unchanged fallback.
The identical reference's 1.0583–1.0883 spread is material at the provisional
1.10 anchor, and historical vector controls overlap it. These results do not
establish the required solution-tier separation.

## Revision addressing QA 6536609292 (2026-10-31)

- Wake: independent `wake.cubin` / `hicache_wake`, 24x256, separate 4 MiB
  buffers, copy-engine plus four SM copies; no starter/candidate CUfunction.
- Sampling: 24 timed pairs for 4 MiB proposal cases and 12 for every other
  proposal case, including all large cases; two checked warm-up pairs throughout.
- Statistic: equal-order means of symmetrically 25%-trimmed log ratios. All
  timing samples remain recorded and every output remains fully checked.
- Identity author comparisons now use identical code in BOTH module slots;
  reusing module zero would miss the slot bias raised by QA.
- The measured row-owned source, plan and summary are preserved as
  `reference/row_copy.cuh`, `row_plan.json` and `row_summary.md`.
- The single reference selected for final GPU validation is `tma_rows`:
  `reference/tma_rows.cuh`, canonical `reference/plan.json`, 16x128 launch for
  one through eight pages and unchanged upstream fallback otherwise.
  `reference/profile.json` fixes that author selection before execution.
- TMA performs descriptor-free SM90 bulk transfers and a double-buffered shared
  transpose. See `reference/TMA_NOTES.md`. It has no hosted performance result;
  the old row-owned numbers above are not assigned to it.
- The prior small-request matrix and its author diagnostics remain historical
  tools under `qualification/legacy_scope.py`; they do not define the current
  evaluator or qualify this restored suite.
- The fixed simple-vector control and the starter remain the required control
  tiers. Measuring every historical optimization is not part of final validation.
  The wrapper packages exactly one submission and runs no nested validation.
- The restored proposal matrix, equal weighting including all large cases,
  untouched SGLang starter, UVM guard and supervisor-owned timing are preserved.
- Result normalization is installed under `/opt/hicache/`, outside the agent
  workspace's engineering feedback sources. Its constant is absent from public
  runtime settings, and both images install byte-identical helpers. This is
  separation of concerns, not a claim that container root cannot inspect it.

The next official collections must compare identity, the frozen simple-vector
control and the selected TMA reference on this SAME protocol on at least three
distinct H100 GPUs per submission, retaining per-case and order spreads. The
TMA reference must pass full correctness before any performance claim. The numeric anchor is provisional until those
measurements show a repeatable, attainable tier gap above host variation. Old
results are not rescored, and a higher anchor alone is not evidence of headroom.
## Historical v1 fixed vector collection (2026-10-31)

Source `fafefc0ce9f5af769fa7ecca464f838e983b09df`, dispatch 41160165393,
collection [41164952768](https://github.com/anthology-research/inference-optimization-1/actions/runs/41164952768),
artifact 13029190618. The official collection result is **failure**: five valid
evaluations completed and one test environment was rejected before any case.
All five valid evaluations are retained below; the missing result is not zero,
a passing result, or a completed six-result collection.

| Trial / environment | Speedup | Reward | Outcome |
|---|---:|---:|---|
| 1 / validation | 1.0194349063 | 0.1943490626 | valid |
| 1 / test | not measured | missing | unsupported driver 580.126.09; zero cases |
| 2 / validation | 1.0110187836 | 0.1101878357 | valid |
| 2 / test | 1.0209650517 | 0.2096505170 | valid |
| 3 / validation | 1.0227054424 | 0.2270544240 | valid |
| 3 / test | 1.0215612031 | 0.2156120313 | valid |

The five completed evaluations used five distinct physical GPU UUIDs. Each
completed all 24 equally weighted original proposal cases and four correctness
edges, with the prescribed warm-ups and balanced pair counts. Recomputing every
case from its raw pairs and the aggregate from all 24 cases matches the official
values. Their geometric mean is **1.0191284176**; this is an incomplete-control
diagnostic, not final reference performance or full baseline calibration.

All use submission SHA-256
`8aa2ec61410118d3a8a8206f0331757e899adb1f0ececa466ad5464506929ef0` and
hosted timing receipt
`781204b9f62557e0a64a8fcf696e330263371b2dc1d3e3bee466b63ca998a517`.
The initially announced local receipt `1e295436...` was serialized with Python
3.10. Python 3.12 adds empty `type_params` fields to class/function AST nodes;
projecting those fields locally exactly reproduces the hosted Worker AST hash.
All four source-file hashes and settings match. No timing-source difference was
found. Subsequent comparisons use the actual hosted receipt on the pinned image.

The unsupported test reported loaded module version 580.126.09 and ran zero
workload cases. Its exact official source/package audit and adapter were added
to both runtimes; memory protection and device access probes are unchanged.
No performance result is inferred for that host. TMA and final identity
measurements remain outstanding.

## Archived measurements and repairs

The following sections describe earlier revisions only; current behavior is
specified above and in `REVIEW_REPAIR.md`.

## Historical hosted result at 68bdc766 (2026-10-30)

The [reference collection](https://github.com/anthology-research/inference-optimization-1/actions/runs/41006577017)
tested the token-owned subwarp8 plan on one-through-four-page requests and
the unchanged starter elsewhere. It returned five valid evaluations:

| Trial / split | Primary speedup | Reward | Invalid |
|---|---:|---:|---:|
| 1 / validation | 1.079735005 | 1 | 0 |
| 1 / test | 1.076715519 | 1 | 0 |
| 2 / validation | 1.079448363 | 1 | 0 |
| 2 / test | 1.081444288 | 1 | 0 |
| 3 / validation | 1.072186950 | 1 | 0 |
| 3 / test | not evaluated | missing | not evaluated |

Trial 3 test was rejected before any case ran because its verifier host loaded
driver 580.173.02, which was outside the then-audited UVM guard table. The
pipeline retried and reached its retry limit on that same unsupported version.
Thus the whole reference workflow failed, despite five valid scores. The
following patch added an exact-source audit and adapter for that driver; hosted
admission subsequently succeeded in collection 41094908284. The measured 1.072–1.081x range overlaps
the historical 1.053/1.081x simple-vector results from different hosts. Those
controls also predate the current wake-up protocol, so a comparable control
remains necessary. This does not close the optimization-headroom Major. The newer row-owned reference described above changes the work partition and
requires its own measurements.

## Historical hosted result at 352241a1 (2026-10-29)

Request 40859881427, collection
[40869994413](https://github.com/anthology-research/inference-optimization-1/actions/runs/40869994413),
artifact 12896155379. Artifact ZIP SHA-256:
`2e4a7fbbf5af60bf6164d3133d143ddba35396cb135ef40b8ce296d03f5b95aa`.
Submission SHA-256: `d213945af109a14e34633416292cdb41bf174f848e691e0b0678f119d178bf89`.

| Trial / split | Primary speedup | Reward | Large-transfer speedup | Invalid |
|---|---:|---:|---:|---:|
| 1 / validation | missing | missing | missing | not evaluated |
| 1 / test | missing | missing | missing | not evaluated |
| 2 / validation | 1.059552421 | 1.000000000 | 0.985798738 | 0 |
| 2 / test | 1.046892923 | 0.937858453 | 0.956921513 | 0 |
| 3 / validation | 1.063267994 | 1.000000000 | 0.939415775 | 0 |
| 3 / test | 1.061050460 | 1.000000000 | 0.926862163 | 0 |

Each completed evaluation checked and timed all 43 cases. All four completed
primary aggregates improved; one was below the 1.05 target. These are actual
results for the page-fused kernel, not for the new fallback plan below.
The complete workflow failed because trial 1 rejected the proprietary NVIDIA
610.43.02 module banner before workload execution. No trial-1 speedup exists;
its failure must not be treated as a zero reward or a passing repetition.

Both completed test splits regressed on all 15 large cases. In trial 3 test,
the 1 GiB contiguous baseline calls took 20.592–20.648 ms versus 23.817–24.088 ms
for the candidate. This repeated slowdown is material; it is not dismissed
as noise. Placement reports do not establish successful memory-policy binding.

## Repair submitted for re-evaluation

1. Keep the measured page-fused source and its 128x256 launch for requests of
   one through eight pages. Use the unchanged upstream source and 32x128 launch
   for zero pages and every request of five or more pages. The rule uses only
   the public page count, applies across all L/D and mappings, and includes
   unscored sizes two and three. Four equality rules express the contiguous
   interval because the existing plan contract does not support inequalities.
   The rule is fixed before execution. It does not inspect case identity,
   fixture contents, evaluation split, timing or host state.
2. This is a conservative boundary around the measured small-request regime,
   not a claim of an optimal crossover or an improvement on every geometry.
   It restores the original large-transfer implementation instead of using
   the repeatedly slower general page-fused path there. All cases remain
   checked and measured. No workload, target, metric or starter is changed
   by this repair. The earlier small-workload scope revision remains explicit
   in REVIEW_REPAIR.md and still requires review.
3. Add only the exact proprietary 610.43.02 source family to the existing
   adapter. The official package checksum and ABI/access-control audit are in
   both runtime/uvm_guard/UPSTREAM_AUDIT.md copies. Access-disable bit 4, mask 7,
   ATS exclusion, per-FD verification, syscall mediation and real device
   access probes remain required. This addresses the observed early banner
   refusal; hosted admission after that point is not established locally.

## Local evidence and limits

CUDA 12.8.93 compiles both entries together to SM90 without spills or barriers:
34 registers for page-fused, 40 for the unchanged upstream entry. The compiled
`.text.direct_page_fused` bytes match the previous local build byte for byte;
`.text.writeback` matches a fresh standalone starter build byte for byte.
Their SHA-256 values are respectively:

- `b5ba60786184fc0c3354493c9270ebf64c56c51eb98e62348370299000aef395`
- `0a27d59aa5dad7c2bc5c99e1c4ecfa5d3551045beb00dfceb5295da8ca99ef80`

All 101 CPU checks pass, including the actual packager, plan selection over
pages 0–128 and generic dimensions, all 15 full-sized page-fused regression
outputs, and exact proprietary-banner/flag rejection tests for both runtimes.
These checks establish source/plan integrity; they do not replace GPU timing
or device memory isolation tests. Identical code can still have noisy timing.

The current evidence does not establish improvement beyond the incomplete
standard-vector controls on other hosts, or identity reward below 0.01.
The reference result is not baseline calibration. Current-scope baseline
statistics remain provisional until the full official baseline succeeds.
The headroom and noise findings are not marked closed by this repair.
