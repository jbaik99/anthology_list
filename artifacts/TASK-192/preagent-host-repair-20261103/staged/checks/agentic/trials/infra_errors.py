#!/usr/bin/env python3
"""Which agent-trial errors are the infrastructure's, and so worth re-running.

A trial that ends in an error is excluded from the reward table, and the trial
matrix gate refuses any errored trial, so before this one rate-limited trial
out of twelve turned `io1/trials` red on a PR whose task was fine. The
errors below say nothing about the task or the agent: a model provider pushing
back, a dropped connection, a Modal sandbox that went away. Every name here was
observed on a real trial before it was added:

* `ApiRateLimitError` -- the provider's 429s outlasted the agent's own retries
  ("exceeded retry limit, last status: 429"), late in otherwise healthy runs.
* `NetworkConnectionError`, `ConnectionError` -- transport failures, including
  a connection dropped two hours into a working trial.
* `NotFoundError` -- "Modal Sandbox ... not found. This means this Sandbox has
  already shut down."
* `DaytonaNotFoundError` -- the same for a Daytona sandbox: PR 136's Argon trial
  lost its sandbox 1h47m in, and the rerun on the same head scored 1.0.
* `DaytonaBadGatewayError` -- Daytona's API answered HTTP 502 ("Failed to get
  session command") while TASK-200's baseline verifier was running
  (2026-10-30, AF-143). Harbor retries the call three times within about ten
  seconds; the 502s outlasted that, and Daytona was healthy within the hour.

plus harbor's other transient provider failures and its two setup timeouts.

Deliberately absent: anything that is a verdict on the agent or the task --
`AgentTimeoutError`, `NonZeroAgentExitCodeError`, the verifier's errors,
context and output limits, refusals -- and `ConflictError`, which is a
configuration Modal rejects every time, not a transient one.

Except for `ApiCapacityError` (already subject to bounded capacity waits),
the trial runner reruns these itself, up to three times, after
a wait that doubles from five minutes (`tools/trial-runner/trial_retry.py`).
Trials run for up to 12 hours, and one that died on an infrastructure error
used to sit unnoticed until someone read the results. A rerun starts the agent
over and pays again for the hours it had worked. The published status counts
these failures. Users request fresh trials with an explicit `/run trials`
command.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

INFRA_ERRORS = frozenset(
    {
        # Model provider, as harbor classifies the agent's output.
        "ApiRateLimitError",
        "ApiCapacityError",
        "ApiOverloadedError",
        "ApiInternalServerError",
        "ApiConnectionClosedError",
        "ApiResponseStalledError",
        # Transport.
        "NetworkConnectionError",
        "ConnectionError",
        # The sandbox went away: Modal, then Daytona.
        "NotFoundError",
        "DaytonaNotFoundError",
        # Daytona's API gateway failing a call to a live sandbox.
        "DaytonaBadGatewayError",
        # Harbor's own timeouts on starting the sandbox and installing the agent.
        "EnvironmentStartTimeoutError",
        "AgentSetupTimeoutError",
    }
)

def is_infra(error: Any) -> bool:
    return isinstance(error, str) and error in INFRA_ERRORS


def count_infra(results_dir: Path) -> int:
    """Trial results in `results_dir` that ended in an infrastructure error."""
    count = 0
    for path in sorted(results_dir.glob("*.json")):
        try:
            result = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(result, dict) and is_infra(result.get("error")):
            count += 1
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--count", type=Path, metavar="RESULTS_DIR", required=True,
                        help="print how many results in RESULTS_DIR are infrastructure errors")
    args = parser.parse_args()
    print(count_infra(args.count))
    return 0


if __name__ == "__main__":
    sys.exit(main())
