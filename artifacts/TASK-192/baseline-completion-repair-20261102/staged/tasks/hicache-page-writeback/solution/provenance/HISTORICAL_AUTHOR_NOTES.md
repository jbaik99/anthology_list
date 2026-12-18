# Historical record before Implementation QA revisions

Statements of current status below refer to the pre-review revision, not the revised runtime.

# TASK-192 implementation and qualification record

Status: draft implementation prepared for a Draft PR and the official baseline
workflow. The current HMM recovery revision passes CPU tests and source builds;
it has not run on H100. Earlier hosted smoke results qualify only the earlier
revision. Full validation, the separate verifier build/run, performance
qualification and agent rollouts remain outstanding. No formal baseline,
calibration, rollout or reference result is claimed.

The ordinary baseline.sh only packages the unchanged starter; solve.sh invokes
it. Diagnostic scripts below are author tools and are not invoked by either
ordinary entrypoint. Historical probe ZIPs must not be submitted as the task PR.

## Blocking qualification work

1. Local static checks, CPU tests and CPU-only compilation were completed as
   recorded below. They do not establish hosted GPU readiness.
2. On the hosted H100, record driver/toolchain versions, image digest, pinned
   allocation limits, GPU/CPU topology, CPU affinity, allowed NUMA nodes, memory
   placement, CUDA pageable access attributes, and process/permission behavior.
   The agent image tag and NumPy version passed the first hosted smoke run;
   the separate verifier image is not yet build-tested. Record and pin the
   tested image digest before final submission.
3. The 2026-10-28 revision replaces the node-wide HMM refusal with a
   process-local UVM guard adapted from Anthology PR #165. It applies exact
   driver-specific access-disable flags before loading CUDA and checks each
   initialized UVM VA space. Stack, heap and mmap read/write denial plus mapped
   host read/write must pass in fresh workers before any submission test. See
   `runtime/uvm_guard/PROVENANCE.md`. x86_64 cross-compilation passed; native
   execution and GPU qualification remain outstanding. Earlier successful
   probes do not qualify this revision.
4. Qualify correctness and the retained negative controls before measuring
   headroom. Verify non-root compiler/worker execution and protected report
   permissions at runtime. Pin both execution paths to the same suitable CPU
   affinity/NUMA policy where permitted. The draft retains one pool per geometry
   and inherits affinity; it does not claim GPU-local NUMA binding is established.
5. Measure upstream-default direct, a predefined global direct-launch sweep,
   per-shape launch-only control, contiguous pinned D2H reference, staged one-slot
   and two-slot comparators. Suggested global sweep: blocks in {2, 32, 128, 256},
   threads in {128, 256, 512, 1024}, using the public matrix only. Freeze one
   global direct setting for comparison and retain the default comparison.
   The final starter choice is additionally subject to the sustained-headroom
   gate below: a launch-tuned direct baseline alone is not sufficient evidence.
   Update both starter copies when that choice is approved and frozen. Do not
   weaken the baseline to create headroom.
6. Measure baseline against itself using the same submission on both sides.
   In addition to paired dispersion, measure supervisor IPC overhead with empty
   transfers. This draft's latency includes request/completion IPC, an explicit
   implementation detail of release-to-CPU-completion measurement. If that
   changes the intended small-case tradeoff materially, revise and requalify
   the measurement protocol before calibration.
7. A planning qualification safeguard from the proposal is a reproducible
   improvement margin exceeding ten times the 95th-percentile absolute deviation
   of baseline-against-baseline aggregate speedup from one. This is an author
   safeguard, not a project acceptance rule. If no clear margin remains, bring
   the evidence to the reviewer; do not amplify noise through normalization.

## Additional admin guidance: sustained optimization headroom

The supplied admin announcement requires useful gains beyond the first obvious
fix, library substitution, standard implementation, or configuration change.
TASK-192 is at risk here: launch tuning is an obvious first change and staged
write-back already exists upstream. A staged comparator outperforming the
original two-block direct launch would not, by itself, qualify the task.

Before proceeding to Check-in, gather comparable complete-call measurements
under the same correctness, placement, scratch, and timing conditions:

| Measurement | What it establishes |
|---|---|
| Upstream default and best global direct launch | Gain from a simple configuration change |
| Per-shape direct launch and ordinary staged one-/two-slot implementations | Gain from standard tuning or adopting an existing method |
| A reproducible geometry-aware combination of those methods | Whether simple selection already captures almost all useful gains |
| Further correct improvements against that strong simple implementation | Whether substantial optimization remains after the obvious changes |
| Baseline-against-baseline dispersion and pinned D2H reference | Whether remaining gains exceed noise and have plausible transfer headroom |

The geometry-aware combination must be a realizable plan selected using only
public measurements, not an oracle that picks a winner from each timed result.
Preserve all measurements and per-case regressions. Examples worth exploring
include copy transaction efficiency, thread/work mapping, chunk scheduling,
and overlap across size regimes; none is assumed to yield measurable gains.

If an obvious configuration or staged switch captures nearly all useful gain,
incorporate that improvement into the starter or propose a workload/scope
revision to the reviewer. Replacing the approved direct starter or materially
changing the workload is a proposal change to discuss, not a silent baseline
substitution. After such a revision, repeat correctness, noise/headroom
qualification, baseline measurements, and affected target calibration.

Do not try to solve a lack of headroom by raising 1.20 to another unsupported
number, weakening the baseline, forbidding ordinary optimizations, or relying
on measurement noise. The final target needs a reproducible valid reference
that attains it and evidence that simple changes do not exhaust the useful
optimization path. If this cannot be demonstrated, flag the evidence to the
reviewer and request a rescope before proceeding further.

The current source is not qualified under this guidance. General hosted-node
compatibility and remaining performance headroom are independent concerns. CPU/static checks can
detect software defects but cannot establish either hosted GPU compatibility
or sustained optimization headroom.

## Agent instruction editorial guidance

Keep the four requested headings: Background, Task, Constraints, Success Criteria.
Background explains why write-back matters and what the baseline does at a high
level. Task contains the necessary I/O, deliverables, and validation commands.
Constraints contain only correctness, fairness, resource, interface, and offline
scope requirements. Success Criteria states complete-call latency, aggregate
speedup, and an explicit numeric target relative to the supplied baseline.

Do not include the reward mapping, split construction, oracle implementation,
poisoning recipe, repetition/alternation details, or verifier gaps in
instruction.md. Do not relocate such details to agent-facing prose merely to
evade that editorial requirement; the runtime contract should explain the
execution interface and timing boundary. Author evidence remains here.

The instruction still explicitly labels 1.20x as provisional because it has
not been measured. This is a source draft, not final rollout readiness. Replace
it with an evidence-backed attainable target before formal Grok trials and
final submission, keeping all target references synchronized.

## Reviewer changes implemented in source

- Agent instructions describe engineering behavior and raw performance. No
  public-score, evaluator-identity, or calibration-agent language is used there.
- Every selected destination word is poisoned with the complement of its
  current expected value before EACH timed baseline/candidate invocation.
- Every invocation checks full destinations, sources, index arrays, pointer
  tables, and guards. Correctness precedes acceptance of any timing result.
- The `already_there` control reads one word per selected page/layer and skips
  bulk copies; it must fail with fresh poison. The CPU test demonstrates why
  stale destination contents would let such a control pass.
- Pristine references and accepted clocks live in a non-CUDA supervisor.
  The worker is separately exec'd, non-root, and starts through the UVM guard
  before loading CUDA. Exact per-process access checks replace the original
  capability-only refusal. The new boundary still needs hardware qualification.
- The no-cheat boilerplate requested in the earlier review is omitted because
  the current repository's blocking instruction check explicitly prohibits it.
  The PR must explain that conflict and retain concrete task restrictions.

## Environment and evaluator layout

Agent and verifier Docker build contexts are separate. Shared source is authored
under `environment/workspace/runtime/` and mirrored under `tests/runtime/`.
The ABI and starter are mirrored too. Keep these copies byte-identical except
for `suite.json`; `author_checks/test_cpu_contract.py` checks drift. The verifier
uses its own root-owned copies, never mutable agent files. The agent image
contains no comparator, controls, final reference, or protected suite.

Complete ordered mappings are partitioned by a SHA-256 bucket, rather than
fixing an address bit or inserting a distinguishing source word. Shape classes
and mapping families are identical. Nonempty complete mappings are disjoint;
empty correctness probes necessarily share their empty mapping. Input contents
are fresh random storage, with separate domain-seeded random streams. Split
information is not passed as an ABI field or allowed as a plan selector. The
public partition rule is inspectable; it is not an isolation mechanism or a
secret. Review trajectories for split-specific behavior and overfitting.

Compilation runs under UID 2000 before fixtures are generated. Only a compiled
device module is loaded. No candidate host object, Python module, recipe, or
shared library is executed. The compiler stages an immutable source snapshot,
uses fixed flags, and rejects external device runtime symbols and module-level
storage. Scratch is limited to the fixed 256 MiB, excluding inaccessible fixed
guard overhead. General driver/compiler vulnerability isolation is outside this
task-level threat model; no claim of a complete arbitrary-code security proof
is made.

## Measurement and reward

For case i and pair r, s[i,r] = baseline_seconds / candidate_seconds.
Discard two fully checked warm-up pairs for each measured case. Take the
median across the following five pairs, then S = exp(mean(log(case_medians))).
R = clip((S - 1) / (S_target - 1), 0, 1). All 24 cases have equal weight.
Correctness-only cases do not contribute to S. Any invalid submission has
reward zero. A correct slow submission remains valid. Infrastructure or trusted
baseline failures leave no reward file and exit nonzero.

Current S_target = 1.20 is the proposal's engineering prior, NOT a measured or
calibrated result. Both settings copies and the instruction agree. Metadata
baseline values are explicitly provisional with planned counts, not observations.

## Lifecycle after implementation

Keep the PR in draft through static/no-op checks and hosted baseline validation.
Run implementation QA and address findings. Mark the PR ready and submit its
link on the Anthology task page for Check-in; proposal approval is distinct
from Check-in approval.

The 2026-10-28 workflow check used the live Contribution Guide and repository
revision 96127bac465936c0f0f1f9153ba4ca0ef0e35cf3. Keep a Draft PR through
automatic static/no-op checks, `/run baseline environment=both trials=3`, and
implementation QA (`/review`). The baseline command is one workflow request
with three paired validation/verifier measurements, not one GPU evaluation.
Every QA finding must be fixed or justified before Ready for Check-in. Mark the
GitHub PR ready AND submit its URL on the Anthology task page; these are separate
actions. Check-in approval precedes calibration/agent trials.

After Check-in approval, `/calibration agents=astra,opus trials=1,1` explicitly
selects the guide's target-setting pair. The current bare `/calibration` default
also includes two Grok Latest trials. `/calibrate` is the older Slack spelling;
the current command parser accepts `/calibration`. Optional `/light` is not a
required step. Timer tooling is injected by the pipeline; do not add timer files
to this package. A recorded calibration attempt now unlocks `/run` in the
pipeline, but a failed attempt is not evidence of an attained target or sign-off.

Review both trajectories, validate outputs, examine raw aggregate metrics, and
resolve reward hacking or measurement inconsistencies. Choose the best valid
full-suite aggregate speedup as the target. If it is <= 1, investigate rather
than inventing a target. Update instruction.md, both settings.json copies, and
every other target reference together. Revalidate the chosen solution on both
splits before treating it as a reference.

The reviewer requested `/run agents=grok-latest,astra,opus trials=4,1,1` with
Grok 4.7. Check the actual model resolution in run records. Do not assume the
calibration trials replace the requested final Astra/Opus records without
confirmation of that reporting policy. Do not run paid commands without the
user's authorization.

Assess four valid comparable Grok rewards: mean <= 0.7 (aim below 0.7 to satisfy
the repository's wording as well), population variance > 0.02. Include valid
zeros; do not substitute invalid/infrastructure failures for legitimate zeros.
If there are fewer than four valid results, repair failures and obtain the
missing comparable runs. Inspect failure causes and trajectories before
changing difficulty. If genuinely too easy or nondiscriminating, revise
workload/optimization scope with review, requalify the baseline and measurement,
rerun affected checks and Astra/Opus target calibration, then obtain four
comparable Grok runs. Do not tune the target solely to force the distribution
or cherry-pick favorable trials. Material benchmark changes invalidate old
performance comparisons even if the pipeline's completion gate carries forward.

Package a verified reference under `solution/reference/` with `reference.sh`
only after one exists. Do not label the staged comparator a reference or invent
reference results. Run the official reference validation before Final Sign-off.

## Completed local checks (2026-10-27; updated 2026-10-28)

- Python AST parsing, JSON parsing, and `bash -n`: passed for 15 Python files,
  8 JSON files, and 4 shell scripts. No shell entrypoint or compiler was run.
- CPU contract tests: 22 passed, zero skips, using Python 3.10.12 and NumPy 2.2.6.
  These cover plan constraints, shared scratch bounds, mirrored runtime/starter
  files, mapping partition membership, the independent indexed-copy oracle,
  fresh destination contents, and the stale-answer negative-control model.
  Five report-entrypoint checks substitute the GPU computation and exercise
  numeric full output, invalid submission reporting, infrastructure failure
  cleanup, quick/full separation, and report-lock exclusion. They do not
  establish actual compiler/worker failure classification or GPU correctness.
  Five additional probe tests cover fresh preparation/inspection ordering,
  meaningful negative-control rejection, failure evidence retention, and ZIP
  contents/entrypoint permissions without changing the source baseline script.
  Three timing-diagnostic tests cover alternating order, ratio direction,
  separate order summaries, and the timing ZIP entrypoint selection.
  Two further checks verify that a focused retry retains the original large-case
  seed index and all warm-up/measured pairs, and wires the intended ZIP arguments.
- Repository static checks: 25 PASS, 1 advisory WARNING, zero FAIL; exit code 0.
  Used the preinstalled Python 3.14.7 because the repository runner's
  `environment_kwargs.py` imports `tomllib`, absent from the host's default
  Python 3.10. No shared checker code was changed.
- Both shell entrypoints now document the actual result path and numeric
  output schema. The static contract check reads only those shell files, not
  the Python implementation they invoke; the CPU report checks exercise that
  implementation's output behavior independently.

The advisory warning is `Eval tell scan` on runtime/evaluate.py's result-file
cleanup. `reward.json` is the required pipeline output, and `reward.txt` is
removed to prevent stale legacy output. These are operational file names,
not agent instruction prose. Retain this explanation for the reviewer rather
than disguising those names to evade the advisory scan.

Local reproduction from the repository root (the temporary dependency directory
contains binary wheels only; project/system dependencies were not changed):

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/tmp/hicache-cpu-check-deps python3 -m unittest discover -s tasks/hicache-page-writeback/solution/author_checks -p 'test_*.py' -v
PYTHONDONTWRITEBYTECODE=1 /home/ubuntu/.local/share/uv/python/cpython-3.14-linux-aarch64-gnu/bin/python3 checks/static/run_checks.py tasks/hicache-page-writeback --json /tmp/hicache-static-results.json --markdown /tmp/hicache-static-results.md
```

NumPy is needed for oracle tests; a skipped oracle test is not validation. The
temporary dependency directory and reports are local artifacts, not shipped
task assets. These checks do not measure speedup or qualify the 1.20x target.

## Checks still requiring builds or hosted execution

- Separate verifier Docker build/run and full-path qualification. Agent image
  build and direct/staged/negative-control compilation passed the first probe.
- Public quick/full and protected full correctness; every negative control.
- Actual compiler failure, worker timeout, wrong GPU, HMM rejection, and trusted
  baseline failure classification, including report cleanup after those events.
- Hosted process permissions, memory access isolation, timing/noise, sustained
  optimization headroom, target calibration, and the remaining lifecycle above.

The full-path checks above remain outstanding; the smoke evidence below covers
only the explicitly listed subset.

## First platform probe package

`solution/qualification/package_probe.py --output <path>.zip` creates a separate
diagnostic upload. Only the ZIP's `solution/baseline.sh` is extended to invoke
`qualification/probe.py` after copying the starter. Normal source entrypoints,
the evaluation matrix, the memory-access gate, and metadata are unchanged. The
adjacent manifest records source/packaged hashes and the ZIP checksum. Do not
use this diagnostic archive as the final PR package.

On the hosted H100 the probe compiles the device sources under the real UID
boundary, checks direct copies (including empty and boundary mappings), staged
copies (including two-slot reuse and a partial chunk), and verifies that
`no_copy` and `already_there` produce destination mismatches. Every individual
call receives freshly prepared contents and is inspected through the existing
CPU oracle. Failure to establish the UVM boundary or ATS exclusion remains a hard failure. The diagnostic
budget is 600 seconds, suitable for an initial 15-minute platform reservation;
image setup and provider delays can still cause the platform run to fail.

The probe prints `HICACHE_PROBE_STAGE` and `HICACHE_PROBE_RESULT`, saves reports
and compiler/worker logs under `/logs/agent/hicache-probe`, and embeds the report
and log tails into the captured `/workspace/submission/summary.md` so failure
evidence is available even when verifier log collection is disabled. A passing
probe is a diagnostic subset, not full public/protected validation, headroom
evidence, an attained speedup target, or completed baseline calibration.

## Hosted smoke evidence: probe 225e8d47

The supplied Harbor archive `TASK-192-probe-225e8d47.tar.gz` records a successful
trial on 2026-10-28 01:46:28–01:48:17 Asia/Seoul. Diagnostic execution took
50.214 seconds. Agent image setup/healthcheck succeeded, no exception was
reported, and artifacts were collected. Verification was explicitly disabled.
This is not a zero-reward outcome: no formal reward was produced.

- All nine checks completed: four direct, three staged, and two deliberately
  incorrect controls (`no_copy`, `already_there`) rejected by destination mismatch.
- Captured kernels.cu and plan.json match the unchanged starter byte-for-byte.
- GPU: NVIDIA H100 80GB HBM3. NVIDIA driver 580.159.03; nvcc 12.8.93.
  The CUDA driver's reported API compatibility version was 13000.
- All worker admissions logged `pageable_access=0`, `host_page_tables=0`,
  `mapped_host=1`, and `uid=2000`. This establishes the observed node's admission
  conditions, not an arbitrary-code isolation proof or HMM-enabled compatibility.
- Inherited CPU affinity spanned 0–175, with memory nodes 0–7; GPU-local affinity
  was reported as 0–21 / NUMA node 0. Placement was not pinned. Affinity visibility
  does not establish the CPU quota actually granted to the sandbox.
- The archive contains no `gpu_environment.json`. The probe's own nvidia-smi
  snapshot, topology, toolchain and worker records are present. Do not claim
  start/end clocks or throttling have been measured from this archive.

The timings are diagnostic only. Even identical direct kernels took 0.384/0.149
ms (one page), 0.477/0.243 ms (three pages), and 0.579/0.367 ms (four pages) in
the two positions. Apparent ratios of 2.58x, 1.96x and 1.58x cannot be optimization
gains. Cold-start, ordering, scheduling and placement effects require further
measurement. This single-pair smoke run does not by itself establish that the
ordinary five-pair alternating evaluator is biased.

The staged single-pair ratios (1.71x, 1.43x, 1.21x) therefore cannot demonstrate
the 1.20x full-suite target or sustained optimization headroom.

## Timing diagnostic (partially completed in probe 8158ea1b)

Package with `package_probe.py --probe timing --output <path>.zip`. It uses two
scattered-mapping geometries: L=16,D=256,pages=4 and L=64,D=1024,pages=64.
For each geometry, a fresh worker/context runs each of three profiles:

1. Identical baseline modules with no warm-up and five alternating measured
   pairs, matching the ordinary evaluator's initial-case pair protocol.
2. Identical baseline modules with two checked warm-up pairs and six alternating
   measured pairs (equal numbers of each order).
3. Baseline vs staged comparator with the same warm-up/repetition policy.

All warm-up and measured calls reset destinations and check complete outputs.
The report separates order-specific and overall medians and preserves each
pair. A completed diagnostic establishes correctness of the sampled runs, not
that the timing noise is acceptable. Interpret identical-module ratios before
any staged ratio. The original evaluator, starter, target and workload remain
unchanged. The initial 720-second diagnostic budget proved insufficient for
all six experiments. Use the focused continuation described below rather than
repeating the full timing ZIP.

Before formal evaluation, also address the newly supplied environment-unsupported
protocol: known pre-test host incompatibility should produce the trusted marker
with no reward. Never use it after tests have started or to retry an incorrect
submission. The first smoke ZIP does not implement that new signaling protocol.

## Timing evidence and budget correction: probe 8158ea1b

The 2026-10-28 (Asia/Seoul) run failed with script exit code 1 because the
author-imposed 720-second diagnostic deadline expired. The recorded elapsed
time was 738.476 seconds, including fixture work before the next deadline check
and cleanup. The traceback is in `Worker.prepare -> send -> wait_io` at the
start of the first large staged warm-up, not inside CUDA execution or an output
comparison. Agent image setup and both compilations succeeded; the worker gate
again reported zero pageable/host-page-table access and UID 2000.

Five of six experiments finished, with 34 fully checked pairs (68 calls):

| Geometry | Profile | Median paired baseline/candidate ratio |
|---|---|---:|
| L16,D256,P4 | identical modules, current five-pair protocol | 0.969736 |
| L16,D256,P4 | identical modules, warmed | 0.988576 |
| L16,D256,P4 | staged comparator, warmed | 0.953241 |
| L64,D1024,P64 | identical modules, current five-pair protocol | 1.002479 |
| L64,D1024,P64 | identical modules, warmed | 0.998667 |

No completed invocation reported a correctness failure. The missing experiment
is L64,D1024,P64 staged_warmed; it has no completed warm-up or measured pairs.
Preserve the five completed records. The large identity result is close to one;
the small case still has appreciable timing spread. The small staged result is
not an improvement, and neither diagnostic qualifies the full-suite target.

The probe preparation underestimated fixture construction, pipe transfers, and
full source/destination validation costs. These occur outside the measured
kernel-call interval but still consume the total probe budget. The previous run
does not separately time these components, so their individual shares are not
known. This is a probe scheduling defect, not evidence that kernels take minutes.

The focused continuation is packaged with `--probe timing-large-staged`, which
invokes `timing_probe.py --case large --profile staged_warmed`. It keeps the same
large geometry, seeds, two warm-up pairs, six measured pairs, alternating order,
and complete checks, for 16 calls rather than the full diagnostic's 84. It does
not rerun the five completed experiments. The diagnostic now also records
fixture generation, worker setup, preparation, inspection and pair wall times
separately from the existing complete-call latency. The 720-second budget and
ordinary evaluator are unchanged. This focused continuation was attempted in
probe 26ca10c0; the environment gate rejected the new node before kernel execution.

## Confirmed hosted compatibility blocker: probe 26ca10c0

On 2026-10-28 11:11–11:13 Asia/Seoul, the focused continuation received an H100
with NVIDIA driver 595.91.07. The CUDA attributes were `pageable_access=1`,
`host_page_tables=0`, `mapped_host=1`; worker UID was 2000. Agent image setup,
healthcheck and both device compilations succeeded. The admission gate rejected
the node before Runtime construction or any kernel invocation. The script exited
1 after 1.654 diagnostic seconds, with zero warm-up/measured pairs. This is not
the prior timeout or an incorrect-output result.

At this revision, the documented HMM limitation blocked an actual hosted run.
Do not remove the gate, treat a compatible earlier host as universal qualification,
or repeatedly launch probes hoping for another host. This prompted the process-local
UVM recovery revision documented next; qualification of that revision is still
required before proceeding.

The new requirements' environment_unsupported.json protocol should classify
pre-test incompatibility in formal evaluation, but does not itself establish
HMM compatibility. This platform Probe has verification disabled and no marker;
whether that retry protocol applies to Baseline probes is unconfirmed. A support
inquiry draft and extracted evidence are retained outside the task package under
artifacts/TASK-192/probe-26ca10c0. No inquiry or new run has been sent/launched.

## Recovery revision after 26ca10c0 (2026-10-28)

The original HMM refusal described in the historical probe records above was
not a general deployment solution. Current source now adapts the actual UVM
admission guard from PR #165, including distinct 580/595 and 610 flag semantics.
It also implements the official pre-test environment-unsupported marker.
The CPU supervisor, full output checks and fresh-destination protocol are
unchanged. The ordinary evaluator now discards two fully checked warm-up pairs
per measured case, matching the need shown by the earlier identity experiments.
Previous timings are historical evidence, not calibration of this revision. No target, baseline or headroom conclusion is inferred from this fix.

The official evaluator begins with all eight memory admission probes before
submission execution. Correctness/negative controls, measurement stability and
simple direct/staged comparisons remain author qualification work; an ordinary
baseline run alone does not establish sustained optimization headroom. Preserve
completed evidence and do not repeat any old diagnostic ZIP: it contains the
obsolete HMM gate.

### Recovery local verification

- 32 Python CPU tests passed, zero skips; this includes actual evaluator loop
  checks that warm-up outputs are verified but excluded from accepted timing.
- Repository static checks: 25 pass, one existing advisory about required
  result-file names in stale-output cleanup, no blocking failures.
- Syntax: 19 Python sources, eight JSON files, four shell scripts passed.
  The bootstrap passed the installed aarch64 g++ C++17 syntax-only check.
- With permission for CPU-only builds, GCC 11.4 cross-compiled the actual Linux
  x86_64 bootstrap, CUDA worker shared library and guard-test executable with
  `-std=c++17 -O2 -Wall -Wextra`. All three passed without compiler warnings.
  The worker linked against the NVIDIA CUDA 12.8 driver stub, not a mock header.
- NVIDIA nvcc 12.8.93 generated compute_90 PTX and ptxas assembled sm_90 cubins
  for the baseline, staged comparator, combined module and negative controls.
  The embedded admission-probe PTX also assembled. No GPU code was executed.
- No x86 virtual machine was booted. Native seccomp behavior, CUDA driver
  initialization, GPU access denial, and both complete Docker image builds
  remain unverified by these local checks.
- No new GPU run or support message was made during local preparation.

The integrated recovery probe source is prepared with a 2400-second diagnostic
budget. It attempts memory admission, all five output-negative controls,
identity timing and five predefined simple plans at two endpoint geometries,
then one checked pair across all 24 development performance cases and four
edge cases. It preserves checkpoints and records an incomplete budget explicitly.
The runtime estimates the next pair's preparation/checking cost before starting it.
This is an author diagnostic, not full repeated/protected evaluation, final
headroom qualification or an attainable-target claim. Compile and review it
before offering any new upload package to the user.
