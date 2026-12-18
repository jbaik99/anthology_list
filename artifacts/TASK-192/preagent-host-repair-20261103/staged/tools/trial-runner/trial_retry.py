"""Which failed trials Harbor reruns on its own, and how long it waits first.

Some failures say nothing about the task or the agent and are worth a fresh
attempt. Trials run for up to 12 hours, and one that died on one of these used
to sit unnoticed until someone read the results and requested another run:

* Infrastructure errors identified by the result classifier
  (`checks/agentic/trials/infra_errors.py`): a model provider pushing back, a
  dropped connection, a sandbox that went away, a setup timeout. Capacity failures
  (`ApiCapacityError`, HTTP 429 equivalent) end after their bounded call or
  preflight wait and require an explicit rerun; they never restart an entire
  trial automatically.
* An unsupported sandbox (AF-32). A verifier that refuses to run on the host
  it landed on (a task's memory guard accepts only the NVIDIA drivers its
  author audited; H100 sandboxes arrive on many) writes
  `/logs/verifier/environment_unsupported.json` with a reason and no reward.
  The pinned Harbor fork raises `EnvironmentUnsupportedError` for that trial.
  The driver cannot be pinned: the Daytona sandbox API offers `gpuType`,
  `target` and `runnerId`, no driver.
* A failed startup healthcheck. Hardware admission performed before agent\n  execution must be able to request a fresh sandbox. Harbor records this as\n  `HealthcheckError`, including permanent installation errors: those exhaust\n  the same four-attempt bound and remain failures. This policy does not retry\n  wrong answers or missing rewards.\n* A Modal sandbox shutting down as Harbor starts it (AF-105, AF-111). It was
  the verifier sandbox Harbor starts after the agent, about one Modal-fallback
  no-op in eight: it printed its CUDA banner, then its first exec
  (`ensure_dirs` in Harbor's Modal `start`) failed with `ConflictError`
  ("Modal Sandbox is shutting down") or `NotFoundError` ("Sandbox ... not
  found"). `NotFoundError` is already an infrastructure error. `ConflictError`
  is not, because Modal also raises it for a configuration it rejects every
  time. Harbor matches `--retry-include` against the class name alone, so it
  retries both kinds: a rejected configuration fails all four attempts, after
  35 minutes of waits and no GPU time, and ends the trial with its own error.
* Daytona's API gateway failing a call to a live sandbox (AF-143). TASK-200's
  baseline verifier ended on `DaytonaBadGatewayError` ("Failed to get session
  command", HTTP 502) after Harbor's own three quick retries of that call. It
  is an infrastructure error. `DaytonaServiceUnavailableError` (HTTP 503) is
  the same kind of failure and has not been seen on a trial yet, so it is
  retried here and stays out of `infra_errors.py`, which lists only observed
  names. HTTP 504 is not retried: the Daytona SDK maps it to
  `DaytonaTimeoutError`, the class it also raises when a sandbox takes longer
  than the task's `build_timeout_sec` to create, which repeats on every
  attempt. A gateway error never reruns a graded trial: Harbor records it only
  from a call made before the verifier returns, and the Daytona environment's
  `stop` logs its own errors instead of raising them, so a 502 while deleting a
  graded trial's sandbox leaves the trial as it was.

Harbor's default retry config retries nothing, so every `harbor run` the runner
starts asks Harbor to rerun these trials on a fresh sandbox, a bounded number
of times. `--retry-include` makes Harbor's include list exactly these types, so
agent errors, wrong answers, timeouts and a reward file missing for any other
reason (`RewardFileNotFoundError`) end the trial as before. A rerun starts the
agent over: a trial that failed after hours of work pays for those hours again.

Harbor sleeps `min_wait_sec * wait_multiplier ** attempt`, capped at
`max_wait_sec`, before each retry. Its CLI has no flags for these, so
`with_backoff` writes them into the job config. The sandbox is gone by then,
so the wait holds a trial slot and no GPU. Calibration drives Harbor by flags
alone and keeps Harbor's one-second wait: its oracle calls no model.

A retried attempt's trial directory is removed by Harbor and its result leaves
the job stats, so it never appears as a failed trial in the published results;
the discarded sandbox's GPU time is still billed and counted by the project
metrics poller, which attributes every sandbox carrying the run's labels to
the run.
"""

from __future__ import annotations

import importlib.util
from typing import Any

from runtime_paths import ROOT

_spec = importlib.util.spec_from_file_location(
    "io1_infra_errors", ROOT / "checks/agentic/trials/infra_errors.py")
_infra = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_infra)

# Four attempts in all. Seven drivers were seen across 27 trials, so three
# retries make an unaudited driver on every attempt rare without letting a
# task that is unsupported everywhere burn a day of sandboxes.
MAX_RETRIES = 3

EXCEPTIONS = ("EnvironmentUnsupportedError", "HealthcheckError", "ConflictError", "DaytonaServiceUnavailableError", *sorted(_infra.INFRA_ERRORS - {"ApiCapacityError"}))

# 5, 10 and 20 minutes before the three retries. xAI capacity shortfalls last
# tens of minutes, so a shorter wait mostly retries into the same one.
BACKOFF = {"min_wait_sec": 300.0, "wait_multiplier": 2.0, "max_wait_sec": 1200.0}


def flags() -> list[str]:
    """`harbor run` flags every run type (trials, anti-cheat, no-op, baseline,
    calibration, reference) passes."""
    include = [part for name in EXCEPTIONS for part in ("--retry-include", name)]
    return ["--max-retries", str(MAX_RETRIES), *include]


def with_backoff(config: dict[str, Any]) -> dict[str, Any]:
    """*config* with the retry waits set; every other retry field stays."""
    return {**config, "retry": {**config.get("retry", {}), **BACKOFF}}
