# Current local repair and review disposition

Evidence is frozen before publication of the completion repair based on
8817daae2. Later official results belong in the PR/evidence ledger; they are not
claimed here. Do not edit solution evidence files solely to append run results
after baseline, because the baseline identity includes the solution tree.

The current cooperative SM-output design and tradeoffs are recorded in
`reference/TMA_NOTES.md`. It changes the implementation, not the 24 equal case
weights, baseline, target, oracle, GPU scratch allowance or cubin rules.
REFERENCE_RESULTS.md records the partial 07b45221b measurements, incomplete
d91561efd collection and af936cb's valid Test 3 regression. The kernel and
plan remain identical to 07b45221b. The current local repair changes trusted
completion waiting after the failed 8817daae2 baseline; see REVIEW_REPAIR.md.
It has no hosted result. Older timings are not measurements of its new protocol.

## Review repairs

- Completion wait: poll both submitted streams before the existing final
  context synchronization in RUN and LINK_RUN. That final barrier, including
  any additional context work and error reporting, stays inside the external
  CPU timing interval. No device timestamp or timing state is introduced.
  Record actual CUDA context scheduling flags without adding a new host gate.
  Source inspection and CPU checks do not prove the 3.2 ms mode was caused by
  the old synchronization call. Both runtimes use the identical implementation.
  A regression fixture retains the original failed 192-pair trusted control;
  its 42/192 slow calls in both slots must still fail the unchanged guard.
- Candidate implementation: preserve d91561efd's coalesced SM-output path,
  input producers, cached addresses and two shared buffers. For non-bulk input,
  each thread drains its own vectors after its input wait, removing two CTA
  barriers per tile in 21 cases, including 12 large ones. The three wide-row
  bulk-input cases keep both barriers. No host selection or baseline fallback
  is introduced. Independent-thread CPU byte tests check this ownership;
  GPU latency and host-class stability are not inferred from those tests.
- Setup consistency: the healthcheck checks installed worker/interface files
  only. CUDA and link admission run in both trusted evaluators before submitted
  compilation or timing. A non-Gen5 host writes the existing protected
  environment_unsupported.json with its reason and no reward, using the current
  documented fresh-host handling. This replaces the new startup link gate that
  ended two evaluations as HealthcheckError in collection 41347146352. Those
  failures had three checks in one sandbox, not verified host replacement.
  This does not claim that every agent session starts on a Gen5 host; that
  requested pre-session guarantee remains a limitation to disclose in review.
- Driver compatibility: add only exact 580.126.16 after comparing NVIDIA's
  proprietary UVM source package with the bundled open tree and pinned upstream
  commit. Disable-HMM enforcement, unknown-flag refusal and all device probes
  remain mandatory. See provenance/UVM_UPSTREAM_AUDIT.md for package hashes.
- Evaluation cost: reuse immutable sources and private oracle storage per case;
  redraw mappings and selected random poison per pair. CPU transport updates
  dirty input pages, but every worker PREPARE still restores ALL source/output
  bytes and scratch. Every warmup/timed output is fully checked. Keep the full
  estimator, pair counts, neutral wake and all before/after controls.
- Quick feedback: four representative payloads through 1 GiB, scattered mode,
  four timed pairs and the normal checked warmups. Quick omits full stability
  qualification and never emits the complete validation reward file.
- Deadline attribution: distinguish per-call expiry from global expiry. Include
  the active call in the stated candidate-dominance share. Trusted overhead
  failures produce an error and no reward, even during a short candidate call.
- Agent-visible framing: use neutral workload names and engineering comments.
  Keep mandatory hardware-error behavior and report files intact.

## Required output: documented contract and reviewer disposition

The current implementation guide requires equivalent submission checks,
correctness criteria, metrics and scoring rules in validation and the verifier.
The current validation-test-contract static check requires reward.json with
numeric aggregate reward, invalid and declared metric fields. This source
therefore retains equivalent result writers. Omitting the validation reward or
independently changing its normalization would break that interface/parity.
The agent instructions and printed/quick feedback contain engineering metrics,
not the reward formula. The installed helper remains readable; relocating it
outside /workspace is not a secrecy boundary against container root.

This is a proposed contract-based disposition of the visibility Minor, not a
claim that the reviewer has accepted it. It reveals neither protected inputs
nor answers. The old TASK_REQUIREMENTS.md blob 963fa0907ba1e4c84c84c47b1f4a8e02e6fe9895
is a historical contract reference; its old main-branch URL is no longer used
as the current source. Current sources:

- https://github.com/anthology-research/inference-optimization-1/blob/main/docs/contributor-guide/implementation-guide.md#33-build-validation-in-the-agent-workspace
- https://github.com/anthology-research/inference-optimization-1/blob/main/checks/static/controls/validation-test-contract/check.py

The same human reviewer accepted keeping the required equivalent reward outputs
in [PR #156](https://github.com/anthology-research/inference-optimization-1/pull/156#pullrequestreview-5697282718)
and [PR #286](https://github.com/anthology-research/inference-optimization-1/pull/286#pullrequestreview-5694550803).
Those decisions explain this disposition; they do not constitute approval of
PR #297 or resolve its performance findings. The agent instructions contain no
reward formula, held-out construction, oracle location or verifier gaps.

No new GPU run, profile switching, probe package or PR-body change is authorized
or performed by this local repair. Evidence documentation does not dispatch any
command or qualify the new source. A changed evaluator/input protocol cannot
reuse af936cb baseline statistics as measurements of this revision.

## Full completion workflow

Baseline and implementation QA precede the platform Check-in request and human
approval. After Check-in approval, a recorded /calibration attempt precedes the
final /run agents=grok-latest,opus,argon trials=4,1,1 job. All six final agent
rollouts must use the same finalized code, with Grok mean reward at most 0.7 and
population variance above 0.02, and post-rollout QA passing. Baseline must remain
near zero and the final reference must reach near-one rewards across six valid
results before platform Submit for sign-off. Reference/baseline repetitions are
not agent rollouts. Astra is not currently available. No such rollout, PR-body
change or platform transition is performed by this patch.

Current process:
https://github.com/anthology-research/inference-optimization-1/blob/main/docs/contributor-guide/task-lifecycle.md

Current task-design requirements:
https://github.com/anthology-research/inference-optimization-1/blob/main/docs/contributor-guide/task-design.md

The approved proposal's Section 03 explicitly directs reporting a narrow,
link-bound result for human review rather than weakening the baseline or
amplifying noise through a lower target. The author therefore requests human
judgment of the preserved original scope only after complete baseline and QA
evidence. It is not a claim that few-percent headroom satisfies task acceptance.
Execution failures are not excused by this disposition.

## Historical author notes

The text below records earlier revisions and their then-current dispositions.
It does not supersede the current status above or the latest repository guide.

# TASK-192 implementation and evidence

## Historical state before the completed 52e84ae9 collection

The latest complete official measurements, including all six row-owned reference
results at source 2fa4641 / 874380b, are in [REFERENCE_RESULTS.md](REFERENCE_RESULTS.md).
The current review response is [REVIEW_REPAIR.md](REVIEW_REPAIR.md). Those two
records supersede older repair descriptions below.

This local revision replaces the baseline-function wake with a dedicated
trusted kernel and independent buffers, expands small-case sampling to twelve
pairs per order, and uses symmetric trimmed-log aggregation with every raw
sample retained and every output checked. A protocol receipt identifies the
worker, wake, estimator and settings. Both module slots are used in identity
comparisons. Old measurements are not relabeled as new results.

The measured row-owned reference and the historical subwarp kernels are
preserved. TMA/transpose is now the single reference selected for final GPU
validation, with its canonical source and plan under `reference/`. It has passed
SM90 compilation and actual-helper CPU byte checks. Its device correctness and
latency still require the official run. There is no new
performance claim or change to the provisional target in this patch.

The official suite now restores the approved proposal's complete 24-case
matrix. Every large case contributes to performance, and `(32,256,8)` is again
included with all three mappings. The small-factorial scope change is withdrawn.
Historical author tools explicitly import `legacy_scope`, while official
validation and artifact analysis use only the restored proposal suite.

## Archived earlier scopes and measurements

The historical evidence below is explicitly separated from the new aggregate.

The starter now uses the measured global upstream launch, 32 blocks × 128 threads,
in both copies. The source kernel is unchanged; the workload revision is described above.
The original direct and request-order staged execution forms remain. The trusted
copy_2d, destination sorting and batch-copy extensions have been removed from
both runtimes, the plan validator/schema and the agent contract.

`solve.sh` only calls `baseline.sh`; no environment flag launches author experiments.
`task.toml` no longer enables an author diagnostic. The comparison program writes
only its explicit output directory and does not alter `/workspace/submission`.
No command in these utilities dispatches a job, commits or pushes.

Two new direct-kernel designs are author candidates, not part of the agent image:
page-owned register streaming and a shared-memory asynchronous pipeline.
See [DIRECT_METHODS.md](comparator/DIRECT_METHODS.md). The e8c0e2d8 GPU experiment
checked these methods but did not establish the 1.20x target. The historically
measured `gather_warp` staging path was missing from that comparison; it is now
restored alongside its flat-gather control. Its source remains byte-identical
to 83679cd. A separate `gather_page_reuse` kernel reuses page mapping and layer
bases across 64 tokens, with four-vector K/V preloads and the same request-order
scratch output. It does not replace the old control or change the trusted runtime.
See [RECOVERY.md](comparator/RECOVERY.md). Optional author comparisons are not
prerequisites for pushing this revision or running official baseline calibration.

## Historical proposal alignment

The reference is hicache_page_writeback_proposal_qa_revision.md, sections 02–05.
Later reviewer corrections strengthen destination reset and HMM isolation;
current repository requirements govern instruction wording and rollout commands.

| Proposal requirement | Current implementation |
|---|---|
| Indexed BF16 K/V copy and layer-to-page layout conversion | Same ABI, full-page mappings, bitwise CPU oracle |
| Direct and bounded request-order staged execution | Only these two forms; 256 MiB total scratch limit |
| Strong global upstream baseline | Original upstream kernel with measured global 32×128 launch |
| Vector width, thread/token/layer mapping and independent work per thread | New page-stream and shared-pipeline device kernels in comparator/direct_methods.cuh |
| Workload revision requiring review | 24 factorial small-request cases; 15 large cases reported separately |
| Balanced pairs, fresh data/mappings and full correctness | Six timed pairs with fresh non-answer destinations and a full check after each call |
| Headroom and simple-control comparison | Human review re-opened the Major. The token-owned reference reached 1.072–1.081x, overlapping vector controls at 1.053/1.081x across hosts; an author experiment cannot establish an advantage before same-host GPU comparison. |
| Hosted measurements and reproducibility | Five valid reference evaluations, one test environment rejection on driver 580.173.02. The audited adapter awaits hosted validation; the new row-owned reference awaits hosted measurement. |

## Measured results, with revision boundaries

- Latest page-fused evidence: see REFERENCE_RESULTS.md for collection 40869994413.
  Do not attribute those measurements to the new mixed execution plan.
- Previous stream8 revision, request 40839787939 / collection 40851449736: identity
  aggregate ratios were 1.0059964641, 0.9991519421 and 1.0003791902. Under the
  1.05 target, their rewards were 0.1199292822, 0 and 0.0075838032. The maximum
  identity reward exceeds the latest review's suggested 0.01 noise criterion;
  first-touch allocation and balanced pairs alone do not close that finding.
  Candidate validation 2 completed at 1.0099800408, with large-case aggregate
  1.0048015231 and no correctness failures. The official job failed, so these
  diagnostic measurements do not qualify the reference or populate baseline
  metadata. The incomplete vector controls on hosts 1 and 3 are not paired
  comparisons with candidate validation 2.
- The 83679cd three-case screen on a PCIe Gen4 ×16 H100 recorded 1.077648x
  for two-slot `gather_warp` with batch copy on L64/D1024/P64 scattered.
  Ordinary individual D2H with the same kernel recorded 1.068990x there.
  Their three-case aggregates were 1.032344x and 1.027832x, respectively;
  neither was an independently confirmed 24-case gain. The frozen kernel hash,
  original plans and measured ratios are in provenance/staged_warp_83679cd.json.
- Official baseline request 40827838583, collection 40831675711, measured
  source 0d6a3aa on 2026-10-29. Bot writeback 3a28fb1 recorded three paired runs:
  validation mean reward 0.020904929311943436; test mean 0.01110722227195549.
  All six evaluations were valid. Those measurements belong to the old workload
  and allocation path. Metadata is provisional again for this material revision.
- The eb39995 qualification reached 1.0240665x over the tuned baseline; the simple
  combination reached 1.0136698x. Their ratio is 1.0102565x (about 1.026% additional
  gain), not the previously stated 2.57%. Identity deviation reached 6.40%.
- The aebc122 transfer experiment (request 40726915782, completion 40735478737)
  completed 809 checked pairs in 2230.1 seconds. All seven transfer candidates
  lost on every screened case. See [TRANSFER_RESEARCH.md](comparator/TRANSFER_RESEARCH.md).
  Its 0.9967x confirmation used the unchanged baseline fallback, so it is not
  evidence for an improved kernel. Its starter reward 0.0041467313 is also not
  a candidate performance measurement.
- On that node, a 1 GiB direct copy took about 20.612 ms (52.09 GB/s); the contiguous
  D2H diagnostic took about 21.901 ms (49.03 GB/s). A measured reference is not a
  physical link ceiling. Small-call PING was 2.774 us, not the older ~0.3 ms;
  PING does not represent total request/launch/completion overhead.
- That node reported PCIe Gen5 ×16. Earlier slower Gen4-node absolute timings are
  not interchangeable. Placement recording is implemented; repeatability of an
  improved submission across two host classes remains unproven.
- The e8c0e2d8 platform probe completed 1,484 successful checked pairs in
  4,081.56 seconds on PCIe Gen5 ×16, driver 595.91.07. Its independent 24-case
  selected aggregate was 0.913851x (11 regressing cases); identity was 0.995613x.
  All 53 correctness edges passed and five negative controls were rejected.
  Several selected profiles reversed from gains in screening to large losses
  in confirmation, despite unchanged execution plans. Inputs, contexts and
  phase history differed; these logs do not isolate the cause. The best single
  screened profile, direct_page_stream8 at 32×128, was 1.037460x but was not
  independently confirmed across all 24 cases. This is not a replacement result.
  The job disabled the official verifier: its top-level zero is not candidate
  reward, and no follow-up official evaluation ran after the author comparison.

The original proposal used 1.20 as an initial hypothesis. This revision uses
1.05 as an initial target, not a measured gain. The 2026-10-29 QA marked the
headroom Major fixed at that checkpoint, but the later human review re-opened
it because simple vector controls already meet this provisional target.
Calibration must set the final anchor with margin above
simple controls and observed identity noise. The required reward-file mapping
remains visible in validation source as a QA Note.

## Historical review dispositions

1. Strong starter: the measured 32×128 global launch is installed in both
   starters. The small-request scope and hosted results closed the previous
   headroom Major in the 2026-10-29 implementation QA.
2. Official execution: solve.sh is baseline-only. Author experiments are separate
   programs; hosted access and available time must be confirmed before dispatch.
   A ZIP is not required for the PR or official baseline, and none is produced by
   these changes. The existing package utility is optional platform tooling.
3. Runtime optimization menu: removed. The original device-code direct/gather
   interface remains consistent across instruction.md, CONTRACT.md and plan_schema.json.
4. Agent wording: current TASK_REQUIREMENTS.md:639-644 expressly forbids the
   generic anti-cheat sentence requested by the earlier proposal review; it is
   omitted under the current blocking instruction-no-cheat check. Offline access
   and concrete modification constraints remain. Fixture comments use neutral
   replay wording. instruction.md contains
   the numeric target and engineering feedback, without author-qualification or
   reward-shape details. The required reward.json mapping remains inspectable in
   validation source. This is a documented visibility exception requiring reviewer
   acceptance; moving its formula to another helper would not make it secret.
5. Previously repaired safeguards remain: fresh non-answer destinations before
   every call; every-byte checks; already-there/no-op negative controls; HMM access
   admission; supervisor-owned reference/timer; pre-timing plan selection; ARM
   handshake, fixed completion response, spin synchronization and memfd snapshots.
6. Previous baseline attribution is corrected above. New-scope baseline,
   driver admission and identity-noise checks remain pending hosted execution.
7. Protected timing admits only a consistently observed PCIe Gen5 x16 GPU
   link across all eight pre-submission memory probes. A slower, missing or
   inconsistent link receipt is an environment-unsupported result, never a
   candidate failure or a scored zero. The agent-visible developer validation
   instead warns and records the link mismatch while continuing, so correctness
   feedback remains available on Gen4 hosts; its performance numbers are not
   comparable to admitted Gen5 timing. Six balanced pairs remain in place; the
   historical 1.006 identity aggregate is retained as a noise observation,
   not silently corrected or treated as a candidate gain.
8. All 15 large cases still run complete timed and correctness checks. Their
   latency is explicitly advisory and does not enter the 24-case reward or
   create a non-regression threshold. Both evaluator reports state this, and
   the agent instruction says it directly.

## Author comparison

`qualification/transfer_probe.py` uses the production clock and full oracle. It
checks negative controls and each entry's generic, empty, single, boundary,
partial-chunk and repeated-source inputs before screening. The three new direct
entries retain 32×128 launches. Six comparator profiles include
the upstream 128×128 launch, frozen previous best combination, flat vector copies
at two launch sizes and ordinary one/two-slot flat-gather staging. Restored
one/two-slot `gather_warp` profiles and two-slot page-reuse gathering replace
the three 128-block direct-method profiles,
keeping 12 screening
profiles plus the frozen 32×128 baseline paired with every measurement. Failed
trusted transfer extensions are not rerun.

All 24 cases receive one warmup and two screening pairs. Selection may depend
only on L/D/page count, aggregating all three mapping modes for each geometry.
Source and selected plans are frozen before two warmups and five confirmation
pairs per case, with alternating order and independent data/mappings. A separate
module-0/module-0 identity control measures noise. Every timed call, including
warmups and the second run of a pair, resets destination contents and checks all
output/source/mapping/guard bytes. No-improvement selection stops without a
baseline-as-optimized confirmation phase. Partial reports never count as success.
For the three additional geometries, the optimized default is an optimized kernel
selected by its full 24-case screening aggregate before confirmation. Those
checks therefore execute new code rather than the baseline fallback. Their
results do not contribute to the task aggregate or alter the selected plans.

Per-case regressions and order medians are reported. The previous arbitrary 2%
per-case and 3%-over-simple gates are removed. The proposal's author safeguard
compares aggregate gains with ten times the observed 95th-percentile absolute
identity aggregate deviation. Additional gain over the simple comparator must
also separate from that noise. Bootstrap estimates are diagnostics, not new task
scoring rules. A one-node `full_suite_qualified` flag explicitly covers only that
node; it is not official approval or two-host evidence.

For an approved second-host confirmation, `--confirm-from <completed-report.json>`
reuses selected plans and skips selection. It rejects mismatched runtime/source,
baseline or target. Record actual CPU/NUMA/link classes; different GPU UUIDs alone
do not prove distinct host classes. The restored comparison has not run on a GPU.

The `--comparison recovery` mode freezes six whole-matrix profiles:
identity, 128-bit vector copy, the historical token-owned subwarp8,
the submitted layer/row-owned reference, historical warp-gather two-slot staging,
and direct_shared_pipeline at 32×128. The submitted reference retains its fixed
request-size fallback; no timing-based winner selection is generated. Each profile receives all
24 cases, first with two warmups/four pairs, then with fresh contexts and independent
inputs for two warmups/six pairs. Within each pass the profiles share inputs and
the worker context. Every call still resets and verifies the destination.
The eighteen proposal cases absent from the revised primary suite receive one
checked diagnostic pair each, with the same fixed profiles; they do not enter
the current aggregate or select a profile.
It records both complete matrices, per-case regressions, identity noise, phase
changes, and each method's same-host ratio to the vector control. Invalid profiles
remain explicitly invalid. Completion is a comparison
result, never qualification or a selected submission, even if a profile exceeds
the target. CPU tests cover that distinction and prohibit calling the selector.

## Local validation and remaining procedure

Run CPU checks from the repository root:

```sh
python3 -m unittest discover -s tasks/hicache-page-writeback/solution/author_checks -p 'test_*.py'
python3 checks/static/run_checks.py tasks/hicache-page-writeback
```

The new CPU model executes the streaming source and specialized/generic shared
fill/drain addressing on 128 scenarios, four paths each. It does not simulate
cp.async concurrency.
Build CUDA device sources and the trusted worker with CUDA 12.8.1. The e8c0e2d8
full-byte GPU checks passed but are not a race-detector proof; restored staging
still needs full-matrix GPU checks and performance evidence before selecting a
reference. Keep profiler/race-check runs separate
from accepted latency measurements.

The complete local CPU suite passes 103 author checks, including actual page-gather
addressing, duplicate sources, nonzero/partial chunks, idle CTAs, vector tails,
guards and source/mapping preservation. CPU-only CUDA 12.8.1 compilation and SM90
assembly pass for all ten kernel entrypoints. Page-gather uses 56 registers with
no spill, shared memory or barriers. These checks are not GPU performance results.

Author diagnostics remain optional standalone tools and never run from the normal
solution entrypoint. No additional diagnostic archive or hosted experiment is a
precondition for the next submission step. Official baseline intentionally packages
the starter, not an author candidate; its expected near-zero reward is baseline
calibration, not a claim that the optimized kernels were measured.

Next: commit/push after author authorization, keep the PR in Draft through
push checks/no-op, run `/review` on that head and address or justify findings
in the PR. Then run `/run baseline environment=both trials=3` and incorporate
any bot statistics commit. All three paired trials must report invalid=0 and
finite near-zero baseline rewards. Only then mark Ready for Review and submit
the PR link and notes on the Anthology task page for human Check-in review.
`/review` is advisory QA, not human approval or performance evidence.

After Check-in approval, run `/calibration`, inspect valid Grok Latest/Opus results,
and update instruction.md and both settings targets consistently. Then run
`/run agents=grok-latest,opus,argon trials=4,1,1`. Four valid Grok results must meet
mean <0.7 and population variance >0.02; infrastructure failures do not count as
valid zero rewards. Reference validation and Final Sign-off remain subsequent work.
The current command spelling is `/calibration`, not the older Slack `/calibrate`.

Earlier author notes are retained in provenance/AUTHOR_NOTES_aebc122.md and
provenance/HISTORICAL_AUTHOR_NOTES.md. Those are historical, not current instructions.
