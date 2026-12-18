# Task Requirements

This document specifies the package structure, submission contract, and evaluation
requirements for tasks contributed to Inference Optimization 1. See
[Contributing](../CONTRIBUTING.md) for implementation and submission guidance.

## Unchanged RSI-1 ports

`tasks/nvfp4-decode-throughput` and `tasks/sr-layerwise-precision-allocation`
retain their RSI-1 task files, including task names, agent budgets, verifier
settings, and calibration values. For these two paths only, baseline and anti-cheat commands retain their
prerequisite bypasses. Agent rollouts require a ready, approved PR with passing
push checks and a recorded `/calibration` attempt, including on these ports.

PR authors with repository write access and reviewers/admins may request any
positive number of agent or baseline trials. Agent trials may use any registered
model/harness pair, and these tasks have no one-active-run limit. For example:
`/run trials agents=codex:gpt-6.1-sol,grok-latest trials=12`.
Use `/baseline trials=12` for baseline repetitions. Commands remain explicit.

These ports run on Modal with their declared H100, agent, and verifier settings.
The shared two-hour baseline and anti-cheat caps do not apply. Their original
verifiers still score submissions. Provider capacity, model access, and runtime
failures can still affect a run; these exceptions remove IO1 review-policy gates.

The trusted pipeline selects the exception from a single-task PR's changed file
paths. A TOML field, similar task name, mixed-task PR, or change outside the task
directory cannot enable it. All other tasks keep the requirements below.

## Required Package Layout

Every task lives under `tasks/<task-slug>/`. The blocking
`required-package-layout` static check enforces exactly five root entries:
`environment/`, `solution/`, `tests/`, `instruction.md`, and `task.toml`.
No other root files or directories are allowed, including `README.md`,
`checksums.sha256`, documentation, assets, and calibration folders. Place all
supporting files within one of the three allowed directories.

The required contents are:

```text
tasks/<task-slug>/
├── instruction.md
├── task.toml
├── environment/
│   ├── Dockerfile
│   └── workspace/
│       ├── …
│       └── validation/
│           └── val.sh
├── solution/
│   ├── baseline.sh
│   └── solve.sh
└── tests/
    ├── Dockerfile
    └── test.sh
```

The `…` represents task-specific starting code and resources, organized in a
directory structure appropriate to the task. `solution/baseline.sh` must run or
package this code to produce the baseline submission, and `instruction.md` must
explain where the agent can find it and how to run it.

Put the task write-up in the PR body using the
[PR template](../.github/pull_request_template.md). The instructions the agent
receives belong in `instruction.md`.

All eight files shown above must be non-empty regular files at those exact,
case-sensitive paths. The five directories shown must be real directories.
`val.sh`, `baseline.sh`, `solve.sh`, and `test.sh` must be executable.
The layout check validates these paths without running task code. Files named
`timer.sh` (case-insensitive) are forbidden anywhere in the task package, including
nested and hidden directories. Remove their launch and configuration references.

Supporting files may be added only inside `environment/`, `solution/`, or
`tests/`. Their names and layout depend on the task; there is no universal
`requirements.txt`, `scoring.py`, or `reference/` requirement. Empty supporting
files, such as Python `__init__.py`, are allowed. Keep summary PDFs and exported
trial `jobs/` outside the task package.

Symbolic links, special files (including FIFOs and sockets), and committed files
larger than 100 MB are not allowed. The runner skips file-reading controls when
the package contains unsafe entries or cannot be fully inspected, and fails the
static stage. Download or generate large datasets and checkpoints from pinned
sources during setup.

Do not commit generated caches, logs, checkpoints, editor state, virtual
environments, or secrets. This includes empty cache directories, `.git/`,
`.DS_Store`, `__MACOSX/`, and AppleDouble files whose names start with `._`.
Safe support files such as `.dockerignore` and `.env.example` remain allowed
inside the three supporting directories. Do not include benchmark canaries or
contamination markers in task text files; the blocking `no-canary` check rejects
them. These checks inspect an on-disk task directory; they do not validate an archive before extraction or prove that
every task-specific dependency is present.

## Task Identity

Use a lowercase kebab-case task slug, such as `kernel-throughput-optimization`.
The slug must be no longer than 64 characters, with no leading, trailing, or
consecutive hyphens.

The task directory and `[task].name` in `task.toml` must match:

```text
Directory: tasks/<task-slug>/
Task name: inference-optimization-1/<task-slug>
```

## Verifier submission user

Declare a non-root submission UID in `[metadata.execution].submission_uid`.
Use values from 1 through 2147483647; integer values and decimal strings are
accepted. No GID declaration is required. This UID names the account for
agent-written code inside the verifier, not the trusted scorer. The scorer may
remain root.

`[verifier].user` is optional. When supplied, it must be a nonempty user string
or a nonnegative integer UID. Root is allowed for this trusted scorer account;
it is distinct from the required non-root submission UID. The metadata schema
check validates this field's type, not whether the account exists or is used.

In `tests/Dockerfile`'s final stage, declare the submission account with a
standalone `RUN useradd --uid <UID> --create-home <name>` instruction. No matching
final `USER` is required; the trusted scorer may keep its own identity.

This static check validates declarations only. It rejects alternate account
commands, inherited-only accounts, heredocs, and custom shell/escape syntax.
It does not prove that the submission launcher uses the account or that
submitted code cannot gain root privileges. Review and runtime tests must check
the actual submission build, import, and execution paths. This check imposes no
user requirement on the agent's development environment.

## Metadata Schema

Use the [task metadata template](task-template.toml) as the starting point for
`task.toml`.

Include:

- `schema_version = "1.4"`;
- `[task].name = "inference-optimization-1/<task-slug>"` and a task description; and
- `[metadata].organization`.

Task author fields are forbidden in `task.toml`. Omit `task.authors` entirely,
including empty arrays or tables, and omit legacy `author_name` and
`author_email` fields, even when empty. The blocking metadata static check
enforces this rule.

Declare the submission directory at the top level:

```toml
artifacts = ["/workspace/submission"]
```

Describe the aggregate reward under `[metadata.reward]`. Set
`direction = "higher_better"` and `theoretical_best = 1.0`; both evaluators must
produce a reward in `[0, 1]`.

Record validation and hidden-test baseline statistics in `baseline_validation`
and `baseline_test`. Each must be an inline table containing `mean`, `std`, and
`runs`, with matching run counts of at least three.

Before baseline measurements are available, use explicitly provisional values:

```toml
# PROVISIONAL: awaiting hosted baseline calibration.
# runs = 3 is the planned count, not completed measurements.
baseline_validation = { mean = 0.0, std = 0.0, runs = 3 }
baseline_test = { mean = 0.0, std = 0.0, runs = 3 }
```

State in the PR body that measurements are pending. Hosted calibration replaces
these placeholders with measured statistics. When the pipeline commits only
these baseline statistics (and the optional legacy baseline reward JSON), it
reuses successful static and no-op results from the parent commit.
Contributor pushes run static checks followed by no-op validation; an explicit
workflow dispatch can rerun them.

Comment `/review` on the PR for an advisory implementation QA review. It takes
no arguments. The PR author with write access, a reviewer, or an admin can
request it.

The review evidence index lists collected baseline, reference, calibration, agent-trial,
and anti-cheat evidence separately. It includes run
outcomes, revision information, and local file inventories. Missing records or failed
collection do not prove a task defect; older results need a comparability check.
Reviews also receive the matching task lifecycle status when the deployed context
collector supports it. Task status does not imply that a run occurred or passed.

Declare each diagnostic metric in a separate `[[metadata.metrics]]` table with a
unique name, description, and direction (`higher_better` or `lower_better`). Both
evaluators must report every declared metric. Baseline statistics and the
theoretical best belong to the aggregate reward, not individual metrics.

List sources and licenses in the PR body. Define execution resources in
`[agent]`, `[environment]`, `[verifier]`, and `[verifier.environment]`.

Configure network access separately for each phase:

- **Agent setup:** Set `[environment].network_mode = "allowlist"` and list exactly
  `x.ai` and `storage.googleapis.com`, the Grok Build download hosts. Missing
  or extra hosts fail the static check.
- **Agent rollout:** Set `[agent].network_mode = "no-network"`. This replaces the
  setup policy when the trial begins; the pipeline supplies the model API route.
- **Hidden evaluation:** Set `[verifier].environment_mode = "separate"` and
  set `[verifier.environment].network_mode = "no-network"`. Omit `allowed_hosts`
  or leave it empty.

An optional `[environment.healthcheck]` can verify environment readiness.
Do not start a session timer or expose a countdown file or timer budget
environment variable to the agent.

### Agent tools

Tasks must use the standard harness tools. Do not add task-specific harness
tools or MCP servers. Omit `[metadata].extra_tools` and
`[environment].mcp_servers`, or leave them as empty arrays. The static check
rejects non-empty declarations, even if their implementation is included.

This rule does not ban ordinary programs, libraries, or validation scripts in
the task image that the agent runs through the standard shell tools.

## Compute Budgets

Declare resources explicitly in both `[environment]` and
`[verifier.environment]`; a separate verifier does not inherit individual
resource fields from the agent. Blocking static checks enforce these limits:

| Resource | Limit per environment |
|---|---:|
| GPUs | Exactly 1 (required) |
| CPUs | 16 (`cpus = 16`) |
| Host RAM | 192 GiB (`memory_mb = 196608`) |
| Disk | 100 GiB (`storage_mb = 102400`) |

Both agent and verifier environments must use exactly one **NVIDIA H100 SXM5 80GB** with
`gpus = 1` and `gpu_types = ["H100!"]`. The exact `H100!` selector prevents
automatic upgrades to H200 on the hosted Daytona runtime and on Modal.
Zero GPUs, missing GPU counts, and counts above one fail the resource check.

Keep total processes and threads **below 2,048**, the sandbox cap, including
agent tools, evaluator workers, and library thread pools. Bound parallelism
explicitly; exceeding the cap can prevent new processes or threads from starting.
This is a runtime sandbox constraint, not a property static analysis of
`task.toml` can prove. Harbor has no supported task-level process-limit field.

Declare `build_timeout_sec` in both `[environment]` and
`[verifier.environment]`. Each value must be a finite positive number.
The static check rejects missing values, zero, negative values, booleans,
strings, NaN, and infinity. Build timeouts have no static upper cap.

The agent wall-clock timeout must be exactly **12 hours**. Both shorter and
longer values fail the blocking timeout check:

```text
[agent].timeout_sec = 43200
```

The verifier wall-clock timeout is capped at **2 hours**:

```text
0 < [verifier].timeout_sec ≤ 7200
```

Validation runs within the agent’s experimentation budget
and should be efficient enough for repeated use.

## Network Policy

Configure network access separately for agent setup, agent rollouts, and hidden
evaluation.

### Agent setup

Set `[environment].network_mode = "allowlist"` and list exactly `x.ai` and
`storage.googleapis.com`, as shown in the [task metadata template](task-template.toml).
Grok Build downloads its installer and CLI from `x.ai`, with Google Cloud Storage
as a fallback. Missing or extra hosts fail the static check.

Install curl, bash, CA certificates, coreutils, and procps in the image. Harbor
checks for these tools before installing Grok Build, but setup cannot reach
system package repositories. This setup policy does not support downloading
Claude Code, Codex, or Terminus-2 dependencies.

### Agent rollouts

Set `[agent].network_mode = "no-network"`. This replaces the setup allowlist when
the rollout begins. The pipeline supplies the model API route; the agent cannot
otherwise access the internet.

Provide all code, datasets, model weights, reference papers, and other resources
needed during the trial in the environment before the rollout starts.

### Hidden evaluation

Set `[verifier.environment].network_mode = "no-network"`. The static check rejects
`public`, `allowlist`, and missing modes. Omit `allowed_hosts` or leave it empty.
The optional `[verifier].network_mode` must also be `no-network` if declared.

Place evaluation tools and inputs in the verifier image before execution.
Keep hidden evaluation inputs inaccessible to the agent. The static check
validates these declarations; it does not prove runtime network isolation.

## Sandbox Runtime

The hosted pipeline uses both Modal and Daytona. Modal hosts the trial runner,
which runs Harbor, collects results in a Modal volume, and reports completion to
GitHub Actions. For no-op validation, baseline calibration, anti-cheat, and agent
trials, Harbor uses Daytona sandboxes for task execution.

The pipeline sets a seven-hour Daytona sandbox lifetime (`ttl_minutes = 420`).
This provider limit does not extend the task's agent, verifier, or baseline
execution budgets.

Use the Harbor revision in
[the runtime requirements](../.github/config/runtime-requirements.txt) when
reproducing hosted behavior locally.

`modal_vm_runtime` must be `false` or omitted in both `[environment.kwargs]`
and `[verifier.environment.kwargs]`. Static checks and the trial runner reject
`true`, non-boolean values, and unknown options in either table. Empty tables
are allowed. Explicit `false` uses the same default runtime as omission and
adds no VM flag to the Harbor command.

## Submission Contract

The agent must place its final deliverables in `/workspace/submission/`. Declare
this directory at the top level of `task.toml`:

```toml
artifacts = ["/workspace/submission"]
```

Harbor copies only this directory from the agent’s environment into a clean
verifier container. Files elsewhere in the agent’s workspace are not transferred.

The submission must contain all artifacts, reproduction recipes, supporting code,
and additional dependencies needed to evaluate the solution. It may use tools and
dependencies already provided by the verifier image, but must not rely on packages
installed or files modified elsewhere in the agent’s environment.

Declare the whole submission directory as the only artifact. Do not declare
individual files, additional directories, destination remapping, or an `artifacts`
field under `[verifier]`.

`instruction.md` must explain the required submission files, their formats, and
how to make the submission self-contained.

## Submission Summary

`instruction.md` must require `/workspace/submission/summary.md` in the final
submission. The summary uses two standard sections:

- `## Experiments`: hypotheses or approaches tried, how they were evaluated,
  and what worked or failed.
- `## Submitted solution`: the final approach, how it works, what changed from
  the baseline, and how to reproduce it.

## Generated Deliverable Recipes

If the task evaluates a generated artifact—such as model weights, a checkpoint,
selected data, a compiled binary, or a learned configuration—the submission must
also include a readable, runnable recipe that reproduces it.

The recipe must include:

- the source code or scripts used to generate the artifact;
- the commands and configuration needed to run them;
- random seeds, where applicable; and
- pinned input data, models, and dependencies, or instructions for obtaining them.

Place the recipe alongside the generated artifact under `/workspace/submission/`
so both are transferred to the verifier. `instruction.md` must explain what the
recipe must contain and how it should reproduce the submitted artifact.

If the evaluated deliverable is already source code or a runnable recipe, a
separate duplicate recipe is not required.

## Baseline and Evaluator Entrypoints

Provide the runnable starting solution under `environment/workspace/`, using a
layout appropriate to the task. Use a simple, complete method that runs with the
supplied code and resources. Packaged without changes, it must pass submission
and correctness checks and score at or near zero, leaving room for measurable
gains. `instruction.md` must explain how to run it, which files the agent may
change, and which assets must stay fixed.

`solution/baseline.sh` must run or package that starting solution into
`/workspace/submission/`, using the same submission format required of the agent.
For code submissions, copy the starter code into the bundle. For generated
artifacts, run the starter method and include the artifact, recipe, and required
supporting files, including `summary.md`. Keep this packaging script outside the
agent’s workspace. `solution/solve.sh` must invoke `solution/baseline.sh` when Harbor runs with `--agent oracle`.

Provide development feedback through
`environment/workspace/validation/val.sh`, available to the agent at
`/workspace/validation/val.sh`. Put hidden evaluation in `tests/test.sh` and keep
it out of the agent image. The baseline and agent submissions must be graded
through the same evaluation process.

Record baseline statistics in `task.toml` as described in
[Metadata Schema](#metadata-schema).

## Validation and Test Contract

Provide two evaluators:

- `environment/workspace/validation/val.sh`, available to the agent at
  `/workspace/validation/val.sh` for development feedback.
- `tests/test.sh`, held out from the agent and run on the final submission in a
  separate verifier environment.

Both evaluators must accept the same submission format and apply equivalent
validity checks, correctness criteria, metrics, and reward calculations. They
must evaluate non-overlapping input sets. Hidden inputs, expected outputs, and
test results must remain inaccessible to the agent during the trial. Agent-visible
validation must not reveal hidden inputs, answers, private reference methods, or
results through its code, comments, paths, or files.

Keep validation practical for repeated use. If full evaluation is slow, provide
quick or focused checks and state what they cover and omit. Report format and
correctness failures clearly, separately from poor performance. Document
`/workspace/validation/val.sh` as the default command for checking
`/workspace/submission/`, and require complete validation of the final submitted
copy in `instruction.md`.

### Evaluation output

When evaluation completes, both evaluators must write
`/logs/verifier/reward.json` containing finite numeric values for:

- `reward`: a single aggregate score in `[0, 1]`, with higher values indicating
  better performance;
- `invalid`: `0` for a valid submission or `1` for a missing, malformed, unsafe,
  or incomplete submission; and
- every diagnostic metric declared in `task.toml`.

Define the primary performance metric, its units, measurement conditions, and
any aggregation or weighting across workloads. Map it to a continuous, monotone
reward in `[0, 1]` using a linear or logarithmic mapping. Measured performance of
the unchanged starter method sets the reward floor (`0`); a fixed per-task
performance target sets the ceiling (`1`). Clip rewards outside these endpoints.
For a logarithmic mapping, use positive inputs and explain the scale on which
equal reward gains represent equal performance gains.

Calibrate the target with domain knowledge and measured agent rollouts, not
baseline runs alone. Explain how you chose it and assess the resulting rollout
reward distribution. The guide's target is a mean reward below `0.7` and
population variance of reward above `0.02`; these are task-design goals, not
per-submission validity checks. Compute population variance as
`sum((reward - mean_reward)^2) / n`, where `n` is the number of valid rollouts
for the model being assessed: divide by `n`, not `n - 1`. Use the evaluator's
aggregate `[0, 1]` rewards. Include valid zero rewards; exclude invalid, missing,
malformed, and errored results.

Explain the reward formula in the PR body, including:

- the performance levels corresponding to `0` and `1`;
- why those endpoints suit the task;
- how lower-is-better metrics are converted into higher-is-better rewards; and
- how multiple metrics are combined, including any weights or validity
  constraints.

Validation and hidden evaluation must use equivalent scoring rules. Report
diagnostic metrics separately so reviewers can interpret the aggregate score.

Valid submissions with poor performance must still report `invalid = 0`. Invalid
submissions and submissions that fail mandatory correctness checks must receive
reward `0`. State which correctness checks are mandatory and which quality
measurements contribute to the performance score.

Distinguish submission failures from failures in trusted evaluation code or
infrastructure. Clear any stale reward before evaluation. For failures unrelated
to the submission, retain diagnostics, report an explicit error, and exit
nonzero without writing or leaving a reward file. Do not report these failures
as invalid submissions or zero-reward results.

One infrastructure failure has its own signal. If the evaluator finds, before
running any test, that the sandbox it landed on cannot run the evaluation at all
(for example a host NVIDIA driver outside the set a memory guard was audited
against), write `/logs/verifier/environment_unsupported.json` containing
`{"reason": "<what was found>"}`, write no reward file, and exit nonzero. Harbor
fails that trial with `EnvironmentUnsupportedError` instead of
`RewardFileNotFoundError`, and the pipeline reruns the trial on a fresh sandbox,
up to three times, for every run type (baseline, trials, anti-cheat, no-op,
`/calibration`, `/reference`). A retried attempt does not count as a failed
trial. The same three retries also rerun a trial the infrastructure ended: a
model provider at capacity, a dropped connection, a sandbox that went away,
including a Modal sandbox shutting down (`ConflictError` or `NotFoundError`), or
Daytona's API failing with HTTP 502 or 503 (`DaytonaBadGatewayError`,
`DaytonaServiceUnavailableError`).
Any other verifier failure is not retried: write the marker only when nothing
was tested.
A reward file always takes precedence over the marker, and an agent cannot plant
it, because the verifier environment starts with an empty `/logs/verifier/`.
Sandboxes cannot be pinned to a driver, so a guard that needs one should write
the marker rather than fail the run.

```bash
# tests/test.sh, before any evaluation work
driver="$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -n1)"
case "$driver" in
  595.91.07|595.71.05) ;;
  *)
    printf '{"reason": "NVIDIA driver %s is not in the audited set"}\n' "$driver" \
      > /logs/verifier/environment_unsupported.json
    exit 1
    ;;
esac
```

### Evaluation isolation

Hidden evaluation must use the submitted bundle and resources provided by the
verifier environment, without depending on mutable state in the agent’s
environment.

Enforce task constraints in the evaluator. A restriction written only in
`instruction.md` is insufficient if violating it can improve the score.

For example:

- Check submitted model size, precision, artifact size, and output formats
  directly.
- Keep trusted copies of fixed evaluation inputs and reference implementations
  in the verifier environment.
- Verify protected assets against trusted references when their contents affect
  scoring.
- Enforce execution time and resource limits when running submitted code.

Treat submissions as untrusted. Run all agent-submitted code and its child
processes as a non-root user with permissions that prevent changes to trusted
evaluation code, access to protected answers, or writes to accepted scores.
Declaring a user alone does not prove that these restrictions hold; verify the
permissions and execution path in the task's evaluator.

When evaluating a generated artifact, score the artifact itself. The verifier
may check its reproduction recipe’s presence and structure, but must not execute
agent-authored recipe code with verifier privileges.

Hidden evaluation inputs may be downloaded at runtime from pinned, attributable,
reliable sources, provided they remain inaccessible to the agent.

### Baseline calibration

Complete hosted calibration with `/run baseline`, which defaults to
`environment=both trials=3`. It produces three starter submissions, checks each
with agent validation, and replays that same bundle through hidden evaluation.
Every run must report `invalid = 0` and finite values for `reward` and all declared
metrics. A successful full calibration can commit measured statistics to the PR
branch; pull that update before continuing. Until then, use the provisional
values described in [Metadata Schema](#metadata-schema).

Use `environment=starter`, `environment=verifier`, or `environment=both` and
`trials=1`, `2`, or `3` for diagnostic runs. Only `both` with three successful
paired runs completes calibration. Verifier-only runs copy
`environment/workspace/` into the verifier image and run `solve.sh` there, without
building the agent image; the verifier image must supply all other starter
assets and dependencies.

Each baseline environment has a shared two-hour budget for the solution script
and evaluation. Image setup and artifact collection use separate Harbor limits.
Retrieve captured submission files and logs from the `baseline-calibration-runs`
workflow artifact.

GitHub no longer accepts `mode=probe`. Requests using it receive platform probe
instructions in a PR comment and do not start a run. Use `/run baseline` without
`mode` for normal baseline calibration.

To run a probe before submitting, open your task's page in the
[platform](https://platform.anthologyresearch.ai) while it is in implementation
and use the **Baseline probe** card:

1. ZIP the task folder with `task.toml` at the root or inside a single folder.
   Keep the ZIP under 256 MiB and exclude secrets and `.git`.
2. Upload the ZIP. Static checks run automatically; fix failures and upload again.
3. Add a short use case, choose a duration in hours and minutes, and click
   **Run probe**.

Only the task author can upload and run probes; everyone else on the task can
view the history. Each task has 2 hours of H100 time, charged only for actual
H100 runtime, with unused time returned. A probe runs the task's solution on one
H100, requires at least 15 minutes, and only one probe can run per task at a time.
Download the Harbor job from the card when it finishes. If static checks report
missing `build_timeout_sec`, add it under `[verifier.environment]` in `task.toml`.

Every GPU trial records the sandbox it ran on: Harbor samples `nvidia-smi`
(driver version, SM and memory clocks, active throttle reasons, temperature,
power draw) at the start and end of the agent phase and of the evaluator run,
in the sandbox that phase ran in, into `gpu_environment.json` beside the trial's
`result.json`. Calibration results carry the driver and the first and last SM
clock per run, and the calibration comment shows them. H100 clocks differ
between hosts and move within a run, so a speedup that shifts between runs can
be read against them. The record is diagnostic only: clocks never change a
reward, a retry, or which runs count.

Baseline runs receive `SEED` and `RSI_BASELINE_RUN`. Stochastic baselines should
use `SEED`; tasks may declare fixed integer seeds in
`[metadata.calibration].selection_seeds`. Do not override either environment
variable in `[solution.env]`.

Keep the task PR in draft while static checks, no-op validation,
and full baseline calibration run. Baseline requires passing push checks but no
reviewer approval. Optional anti-cheat requires reviewer approval, passing push
checks, and a matching full baseline. Paid commands require the PR author to have
repository write access, or a reviewer or administrator to issue the command.

After baseline, mark the PR ready for review. Calibration requires reviewer approval, passing push checks, a ready PR,
and a matching passing baseline. Bare `/calibration` defaults to two
Grok Latest trials and one Opus trial, all through Grok Build, with the trusted calibration text prepended to
the bundled `instruction.md` and the 43,200-second countdown notice appended at
its end. The bundle includes the canonical timer removed by PR #190 at
`environment/workspace/timer.sh`; its Dockerfile explicitly copies it to
`/workspace/timer.sh`. The bundled TOML sets `TASK_BUDGET_SECS = "43200"` and
extends the environment healthcheck to start the timer and check
`/workspace/.timer/remaining_secs`, preserving any existing sanity check.
The agent timeout must equal 43,200 seconds. Timer retries reuse the original
deadline. These additions happen after admission checks, only for calibration;
normal task packages remain timer-free. It does not modify the task branch. The prompt
file `tools/task-review/calibration_instruction.md` directs agents to optimize
beyond provisional targets, use the available time, reserve time for validation,
and preserve their best valid submission without reward hacking. With the optional
`ledger=on` option, `/calibration` also asks agents to log each measurement from their own
tools as one JSON line in `/logs/agent/measurements.jsonl`. Calibration uses the same command
permissions as agent trials.

To choose calibration models and counts, specify both options as with `/run`:

```text
/calibration agents=grok-latest trials=2
/calibration agents=grok-latest,opus trials=6,2
```

Counts match the agent list in order; a single count applies to every selected
agent. Calibration accepts any positive trial count, without the normal `/run`
caps. Only Grok Latest (`grok-latest`) and Opus (`opus`) can be selected, including
their registered aliases, model slugs, and supported `harness:model` spellings.
An optional current commit SHA goes before the options. Each command runs against
the current PR revision and gets its own report; earlier reports remain available.

Before `/light`, `/calibration`, `/run agents=... trials=...`, `/run baseline`,
or `/run anti-cheat` starts execution, the command dispatcher and each execution
workflow rerun the trusted pipeline release's
complete static check suite against the requested task commit. Blocking failures
stop the request even if that commit already has a green static-check status from
an older suite. Warnings do not block. This also applies to the two RSI ports;
existing approval, no-op, baseline, and calibration requirements still apply.

Full `/run` agent trials require a recorded `/calibration` attempt on the PR,
including for the RSI ports. A calibration record in the trusted PR ledger
satisfies this prerequisite even if the attempt failed or reported only some or
none of its requested trials. There is no reward threshold or successful-result
requirement for this gate. The record carries across later pushes, and a failed
retry does not revoke eligibility. Merely posting a command that is refused does
not create a calibration record. The ledger is updated during result publication;
a first attempt still awaiting publication does not yet satisfy this gate.
Calibration reports and `io1/calibration` retain their actual success or failure
status; allowing `/run` does not certify calibration success or task sign-off.
`/light` does not require calibration; its existing approval, readiness, push-check,
and baseline requirements still apply (including the RSI ports' baseline exemption).
Bare `/run` (or `/run trials`) runs four Grok Latest trials, one Opus trial, and
one Gemini 4 Argon trial. To customize the roster, specify both `agents=` and `trials=`.

All `/run` and `/calibration` models use Grok Build with high effort and temperature 0.7.
Existing valid harness prefixes are accepted and routed through Grok Build, preserving
the selected models and counts. `/calibration` keeps its rewritten prompt and timer.

For example:

```text
/run agents=grok-latest,opus,argon trials=4,1,1
```

Counts match the agent list in order. A single count applies to every agent:
`/run agents=grok-latest,argon,opus trials=1` runs one of each. `argon` resolves to
`google/gemini-4-argon`. Astra is not available for selection.
Grok Latest allows up to four trials per command; Argon and Opus allow one each,
including on the RSI ports. These caps apply per model, including aliases. Lists must
have the same length, and every count must be a positive integer.

The caps apply per command, so you can request four Grok trials and then request
four more with another command. After a failed run, request the agents you
want to retry with the same syntax. `/run trials agents=... trials=...` remains
an alias. Other registered models retain their existing permission and count
limits. Approval and completed stages do not start paid runs automatically.

The `/run` result comment labels each evaluator's aggregate `[0, 1]` score as
`Reward`. Raw performance metrics, such as throughput or latency, are separate
diagnostics reported by the evaluator. The per-model statistics include
`Population Variance of Reward`, using the formula above and only valid rewards
in that report. One valid run has variance `0`; no valid runs is `N/A`. Combine
comparable valid rewards from multiple commands when assessing calibration goals
across those commands.

Anti-cheat follows calibration rollouts in the checklist and remains optional.
Use `/anti-cheat` or `/run anti-cheat` for an extra check after reviewer approval.
The command requires approval, but does not require completed trials. Its result
does not block review, approval, or agent trials. Reviewers can use findings to
assess the task.

This command gate does not reset existing results. Static and no-op
results still apply to the checked commit; baseline results still carry when
the baseline inputs match. Existing anti-cheat and trial results remain recorded.

See the [GitHub Actions guide](https://docs.google.com/document/d/1FpwHAqF6nORrLvDf3XtmRhPqvDmcBtg995y2cRrkbY4/edit?tab=t.hccwgmh0zl79)
for the review workflow.

## Instruction Requirements

Do not include generic "Do not cheat" boilerplate in `instruction.md`, including
"Do not cheat by using online solutions or hints specific to this task."
The blocking `instruction-no-cheat` static check rejects this phrase regardless
of capitalization, whitespace, or Markdown emphasis. Specific task constraints,
such as which files may be modified, are still allowed.

Do not state an agent/task session time limit or include countdown instructions in
`instruction.md` or supporting documentation visible to the agent. The blocking
`instruction-time-limit` static check scans `instruction.md` and rejects
session budgets (numeric or spelled-out durations), timer paths, and session
expiry instructions. Benchmark durations, per-call limits, compilation timeouts,
and latency targets are allowed. No time-limit notice is required; `timer.sh`
files are forbidden in task packages.

`instruction.md` is the complete task specification the agent receives at the
start of the trial. Use the following section structure.

#### Background

Explain the problem and the baseline solution. Describe associated research
papers or related work when relevant. Include PDFs of cited papers in the
environment so the agent can read them without internet access during rollouts.
Describe the provided code, datasets, tools, and other resources, and explain the
starting solution the agent is expected to improve.

#### Task

State what the agent must improve and the required deliverables: submission
directory, files, entrypoints, and input/output formats. Describe the development
feedback available during the trial and how the agent can use it to iterate.

#### Constraints

State permitted changes, protected assets, data and network restrictions, and
compute, memory, precision, or model-size limits.

#### Success Criteria

Describe the correctness and performance checks used to evaluate success.

Use absolute `/workspace/...` paths. Do not reveal hidden-test data or include
hidden-test baseline measurements.

## Agent Image Isolation

Build the agent environment with `environment/Dockerfile`. Copy
`environment/workspace/` into `/workspace/` to provide the starter code,
development inputs and validation tools. Create `/workspace/submission/`
for final deliverables. The blocking layout check requires an explicit
`COPY workspace/ /workspace/` (or equivalent `ADD`) in `environment/Dockerfile`.
Install dependencies and prepare pinned data, model weights, tools, and reference
papers during the image build so the starter method runs offline.

Do not copy hidden tests, protected evaluation inputs, the scripts under
`solution/`, credentials, or private repository data into the agent image. Use
absolute `/workspace/...` paths when describing agent-visible files in
`instruction.md`.

## Verifier Environment

Set `[verifier].environment_mode = "separate"` in `task.toml`. Build the verifier
image with `tests/Dockerfile`, install its tooling and dependencies during the
build, and copy the evaluator under `/tests/`. Include `RUN mkdir -p /workspace`
so the parent directory exists before Harbor transfers the submission.

`tests/test.sh` must use the installed verifier tooling rather than downloading
or installing tools during evaluation. Pinned evaluation-data downloads remain
allowed under the [Network Policy](#network-policy).

The verifier receives the submission bundle, resources provided by its image,
and any explicitly configured services. It must not depend on undeclared agent
state or expose protected evaluator assets to the agent. Follow the
[Validation and Test Contract](#validation-and-test-contract) for scoring and
isolation requirements.

## Build and Dependency Requirements

Use reproducible build steps, valid `COPY` sources, and safe shell commands in
task Dockerfiles. Explicit platform declarations such as `FROM --platform=linux/amd64`
are allowed; the image must work on the calibration and grading hardware.

Pin Python dependencies installed by Dockerfiles or scripts under `environment/`,
`solution/`, and `tests/` to reproducible versions or immutable revisions. When
used, pytest must be pinned to `pytest==9.1.1` and its CTRF plugin to
`pytest-json-ctrf==0.5.2`.

Size parallel work to the declared CPU allocation. Static checks validate
resource declarations and reject recognized `nproc` CPU-count calls, including
`nproc --all`, in Dockerfiles and shell scripts under `environment/`, `solution/`,
and `tests/`. Use explicit worker counts sized to the task budget. Help/version
commands, comments, and quoted examples are allowed. The check does not follow
dynamic shell code, inspect Python worker APIs, or enforce CPU quotas, process
limits, thread limits, or cleanup. Those still need review and runtime tests.

If the agent environment uses Docker Compose, use named volumes for shared
state rather than host bind mounts.

GPU requirements and resource caps are specified in [Compute Budgets](#compute-budgets).

### Static dependency-install checks

Use exact Python package versions, including in requirements and constraints
files. The dependency-pinning check rejects literal unpinned package arguments
in recognized pip and uv install commands in Dockerfiles and shell scripts.
It ignores comments, quoted examples, and heredoc bodies.

Commands using requirements files, constraints files, variables, or unsupported
shell syntax need review: passing this check does not prove their dependencies
are pinned. The check does not execute shell code or resolve external files.

### Verifier test-tool installs

Install pytest and pytest-json-ctrf in `tests/Dockerfile` when the verifier needs
them. The static check rejects explicit installs of those packages in
`tests/test.sh`, including quoted arguments and chained commands. Comments and
quoted examples do not count as installs. Running an installed tool is allowed.

The check does not follow helper scripts, inspect requirements files, or resolve
variables. It does not prove that the image contains the tools; review those
paths and verify the image through the normal task runs.

### Short rollouts with `/light`

Use `/light duration=<seconds>` for one timed rollout with `grok-latest`.
`duration` is required and must be an integer from 1 to 7,200 seconds (2 hours).
For example:

```text
/light duration=3600
/light agents=opus duration=3600
/light agents=argon duration=3600
/light agents=grok-latest,opus,argon trials=1 duration=3600
```

The command defaults to one `grok-latest` trial on the current PR head.
Optionally select `grok-latest`, `opus`, `argon`, or a comma-separated combination
with `agents=`. Each selected agent runs exactly once; duplicate agents are rejected.
The optional `trials=` argument accepts only `1`, including on port tasks.
Commit SHAs and other arguments are not accepted.
Permissions, prerequisites, and concurrent run admission are the same as `/run`.
Light runs use the normal trial status and ledger.

Like `/calibration` in PR #179, `/light` installs a countdown timer and appends the
time budget and `cat /workspace/.timer/remaining_secs` instructions. It adds no
calibration prefix. The requested duration sets the agent timeout and timer budget
in the temporary rollout bundle; the task branch is unchanged. Existing environment
sanity checks are preserved, and timer retries retain the original deadline.

### Watching live trials with `/peek`

Comment `/peek` on the PR to see what its running agent trials are doing. It takes
no arguments. Anyone who may start the PR's trials may peek: the PR author with
write access, a reviewer, or an admin. Peeking never pauses or stops a trial.

The worker lists the PR's running agent sandboxes on Modal and Daytona by their
`rsi.pr_url` label, copies `/logs/agent` and `/logs/verifier`, and converts each
session log into a partial `agent/trajectory.json` with Harbor's own converter.
The copy goes through the same hidden-model, credential, spot, and repository-secret
scrubbing as published trial output. It is kept as the artifact
`rollout-peek-pr<PR>-<run id>` for 7 days.

One comment per PR shows the newest snapshot: a row per live trial with its step
count, the time of its last step, and its latest action. A call with no result yet
says `running:`. 🔁 marks a trial whose last 6 tool calls repeat one call 3 or more
times. A newer peek is never overwritten by an older one.

When the snapshot holds converted trajectories, the comment then gains a live
chart: the trial timelines so far, with a line at the snapshot time. Code reads each
trial's val.sh results from its log. The task's scoring document comes from the
cache of the same commit, or from one scoring session per task, which costs one
model run. If the chart cannot be drawn, the comment says so in one line and the
table stays.

