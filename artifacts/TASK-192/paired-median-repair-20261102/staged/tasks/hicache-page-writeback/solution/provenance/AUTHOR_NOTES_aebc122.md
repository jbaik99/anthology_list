# Historical record from aebc122; superseded by solution/AUTHOR_NOTES.md

# TASK-192 implementation and qualification record

## Recorded results and current revision

The official baseline request `40635805457` completed on 2026-10-28 for source
`90d24e05c7bb9b8d7e521fde2110a40015a35edb`. The completion workflow was
`40644561890`; bot commit `7829405796ec594096398c275f8c571289d49804` wrote the
measured statistics to task.toml:

| Evaluator | Runs | Mean reward | Sample standard deviation |
|---|---:|---:|---:|
| Validation | 3 | 0.000991294274914 | 0.0017169720494 |
| Test | 3 | 0.00766599290104 | 0.010812216676 |

Those observations establish successful execution of that revision. They do not
establish launch qualification, sustained headroom, or the revised runtime's
performance. The metadata preserves them as historical observations, explicitly
requiring replacement after the revised baseline is measured. The 1.20 target
remains an engineering prior until hosted qualification and later agent calibration.

The current changes address Implementation QA on PR #297. Local validation is
recorded separately from hosted execution. No measured gain is claimed for the
new transport, synchronization policy or vector comparison kernel. The starter
plan is deliberately not changed to an unmeasured guess: the author batch exports
a measured candidate global plan, and an author must freeze it into both starter
copies before requesting the next official baseline.

## Review dispositions

1. **Strong baseline and sustained headroom.** `qualification/qualify.py` covers
   the 16 predeclared global direct launches, four staged configurations (one/two
   slots and two memory budgets), two flat-vector launches, four optimized
   warp-row direct profiles and four optimized gather profiles: 30 profiles on
   all 24 public performance cases. Survey and confirmation use disjoint seeds.
   Selection depends only on L/D/page count; it aggregates all mapping modes.
   Confirmation includes the upstream default, the selected global baseline,
   geometry-specific launch tuning, one-/two-slot staging, a realizable simple
   combination (including flat vectorization) and the optimized combination.
   Flat vectorization alone is not counted as sustained optimization headroom.
   Every entrypoint also receives direct edge-case coverage, independent of any
   geometry rule's fallback. Every call has fresh non-answer
   destinations and complete checks. Measurements are still required; script
   availability does not resolve this finding by itself.
2. **Documentation and file acceptance.** Missing or differently titled summary
   text cannot invalidate a submission. Only kernels.cu, plan.json and supported
   .cuh headers enter the loader/compiler. Unrelated files are ignored. Source
   limits, ABI protection and actual plan validity remain enforced and documented.
3. **Placement and host dependence.** Before host-pool allocation, the worker
   attempts CPU and memory-policy binding to the GPU-local NUMA node. Diagnostics
   include binding errors, effective affinity, PCIe current/max link properties,
   sampled pinned-page placement and nvidia-smi topology. Unavailable information
   is explicit. The author batch measures contiguous D2H in the same worker/pool
   placement. Two distinct host classes must confirm the same baseline and the
   same improved plans; this empirical comparison is pending.
4. **Agent-facing wording.** Author status and launch-tuning hints were removed
   from instructions, settings and starter summary. Detailed historical guard
   audits moved under solution/provenance; required original attribution remains.
   Normal output, details.json and quick.json contain performance/validity
   feedback without reward. The required full reward.json still uses the same
   mapping in validation and tests. **Explicit exception:** its mapping remains
   inspectable in the supplied validation implementation. The repository requires
   the reward artifact in the agent environment, and source visibility cannot be
   treated as secrecy. We retain a transparent matching implementation instead
   of claiming to hide it behind a file permission or obscured code. This is the
   review's stated alternative of documenting unavoidable exposure; reviewer
   acceptance of this explanation remains required.
5. **Measured metadata.** task.toml now labels the prior measured run/revision,
   and these notes distinguish measured baseline observations from the unmeasured
   target and the revised implementation.
6. **Small-case timing overhead.** Geometry-only selection and command formatting
   precede the clock. Completion receives a fixed five-byte message; the context
   uses spin synchronization. The external supervisor still owns the accepted
   clock. Raw control-message round trips and checked empty transfers quantify
   overhead; no noisy overhead estimate is subtracted from candidate time.
7. **Validation cost and deadlines.** Multi-GiB payloads use size-sealed CPU memfd
   transport, replacing pipe copies. The worker's input descriptor is read-only;
   input/snapshot mappings exist only during trusted preparation/inspection and
   are never registered with CUDA. Pristine references remain private in the CPU
   supervisor. Every output, source, mapping, pointer table and guard is still
   checked after every call; no hash-only or sampled correctness check replaces
   that contract. The 30-second operation deadline spans partial I/O. An overall
   timeout during candidate execution is invalid; trusted-phase timeouts remain
   environment failures. Limits are documented. Quick mode omits the large
   geometries; full mode retains all 24 cases and four edges. Actual reduced
   runtime and small-case noise must be measured on H100.
8. **Build reproducibility.** Both images pin CUDA 12.8.1's manifest digest
   `sha256:520292dbb4f755fd360766059e62956e9379485d9e073bbd2f6e3c20c270ed66`.
   nvcc/ptxas versions are recorded in results. apt versions remain unpinned to
   comply with the repository's Dockerfile checks; the base digest alone does not
   freeze packages subsequently downloaded by apt. The pinned images must be
   built on the hosted platform; a local source build is not that evidence.

## Author batch and evidence handling

The baseline.sh still only copies the starter. A temporary private
`[solution.env] HICACHE_AUTHOR_QUALIFY = "1"` makes solve.sh then run the author
comparison batch with a 6000-second budget and one screening pair. After pushing the reviewed changes,
request exactly `/run baseline environment=starter trials=1` on the Draft PR.
Remove that temporary environment table before full baseline calibration.
This is a diagnostic run, not completed official baseline calibration.

The latest platform upload failed before measurements because the worker could
not open `/sys/module/nvidia/version`. Do not repeat that upload. The GitHub
baseline path has previously passed admission, but compatibility of its next
host remains to be checked. The batch now records supervisor and worker access
errors separately; the native guard still must pass without any bypass.

For archive tooling only (not the next requested execution path):

```sh
python3 solution/qualification/package_probe.py --probe qualification --output /absolute/path/qualification.zip
```

The archive appends the diagnostic to baseline.sh and normalizes solve.sh to
invoke only baseline.sh, preventing a duplicate diagnostic. Never replace normal PR
entrypoints with that archive's override. The batch defaults to 6600 seconds,
one survey pair and two checked warm-up plus five measured confirmation pairs.
Set `--qualification-budget-seconds` when packaging to fit the actual available
probe duration, leaving time for setup and artifact collection. This bound is
not a measured completion-time estimate. The platform's per-task probe-time
quota is separate from the PR's suggested monetary budget; neither guarantees
two distinct host classes. Do not issue a second upload without checking the
first report's elapsed time, host identity and retained evidence.
It retains partial results and exits nonzero if its budget is insufficient; it
never labels an incomplete matrix as a successful qualification.

The GitHub diagnostic on commit 257ad41 passed memory admission and all five
negative controls, then exhausted its old 3300-second allowance after 22 complete
survey cases (1323 stored pairs including the partial next case). This is not a
successful baseline or performance qualification. The revised batch retains all
30 plans and 24 cases, but screens once, coalesces identical selected commands
with explicit `same_execution_as` records, and reuses workers/fixtures across
correctness-only plans. Independent confirmation still uses two warmup and five
measured pairs. The identity comparison runs module 0 twice, in the same worker,
and records both actual module indices; it never substitutes the baseline entry
from the combined candidate cubin. This shares fixture construction with the
other confirmation plans while keeping identity timings separate.

The supervisor now caches contiguous expected destinations privately and uses
exact libc byte comparison for every destination/source byte after every call.
Snapshots, guards, fresh destination resets and source restoration remain in
place. Extra private reference memory is at most 2 GiB for the largest geometry.
Snapshot transfer and CPU oracle time are recorded separately. The CPU-only
benchmark measures this comparison cost, not GPU kernel performance.

`estimate_budget.py prior-qualification.json` projects the revised workload from
retained hosted costs without claiming any CPU speedup: about 92.5 minutes from
per-case median costs, 93.8 minutes from p95 costs, including a 600-second overhead
allowance and conservatively no confirmation alias savings. This is a projection
on the observed host, not a completion guarantee on another host. The 6000-second
author cap leaves 1200 seconds in the runner's shared 7200-second budget; the prior
subsequent validation took about 792 seconds. Image setup is separate. Do not
reuse partial survey ratios as new confirmation evidence or freeze the target
from these incomplete results.

On the first host, the batch writes `chosen-baseline.json`,
`confirmation-plans.json`, `qualification.json` and combined device source under
`/logs/agent/hicache-qualification`. It embeds the report in the captured
submission/summary.md as a recovery copy. For the second host, use the first
host's plan files as `solution/qualification/fixed-baseline.json` and
`solution/qualification/fixed-confirmation-plans.json` before packaging. The same
plans are then confirmed without selecting a different solution for that host.
The second host skips the launch survey and repeats the controls, identity,
confirmation, contiguous-copy measurements and correctness edges.
Do not infer different host classes from different GPU UUIDs alone.

```sh
python3 solution/qualification/analyze_qualification.py host-a/qualification.json host-b/qualification.json --output comparison.json
```

The analysis rejects incomplete matrices, missing controls, mismatched code or
plans, and identical observed host classes. It recomputes ratios from raw timings.
Its headroom flag requires the optimized combination to reach the current target
on both hosts and its gain beyond the strong simple combination to exceed ten
times observed identity noise. This is an author safeguard, not a company rule,
confidence interval, or substitute for inspecting per-case regressions. A failed
flag is not a reason to weaken the baseline or manufacture a target.

`comparator/OPTIMIZATION_NOTES.md` explains the actual performance candidates,
their tradeoffs and their evidence. The current optimized device kernels passed
CPU execution of their indexing/dispatch code and SM90 compilation (56 registers,
no spills). These checks establish neither GPU correctness nor speedup.

Only after inspecting this evidence should the chosen global plan be copied to
both `environment/workspace/starter/plan.json` and `tests/starter/plan.json`.
Record that choice, ensure the reference source/plan matches the measurements,
then rerun the official baseline against the frozen revision.

## Remaining official workflow

Remain in Draft PR through automatic static/no-op checks, the new
`/run baseline environment=both trials=3`, and `/review` on the revised task.
This baseline command requests three paired validation/verifier runs. Resolve or
justify all QA findings, mark the GitHub PR ready, and submit its URL for Check-in
on Anthology. These are separate actions. A previous completed baseline does not
qualify changed timing or a changed starter.

After human Check-in approval, run target calibration with
`/calibration agents=astra,opus trials=1,1`, review valid trajectories, and update
instruction.md and both settings.json targets together. Then obtain the required
`/run agents=grok-latest,astra,opus trials=4,1,1` results: four valid Grok rewards
with mean <=0.7 and population variance >0.02. Package a valid reference in
solution/reference/ with reference.sh and run `/reference` before Final Sign-off.
Do not count infrastructure errors as valid zero-reward trials.

Commit/push remains subject to the user's separate approval. No author utility
posts comments, requests remote jobs, or changes the baseline automatically.
Historical probes and earlier local test counts are retained in
`provenance/HISTORICAL_AUTHOR_NOTES.md`; they are not results for this revision.
