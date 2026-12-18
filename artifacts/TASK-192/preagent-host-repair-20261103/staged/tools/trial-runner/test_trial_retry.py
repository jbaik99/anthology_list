"""Every harbor run the runner starts retries an unsupported sandbox, a Modal
sandbox shutting down, and eligible infrastructure errors after an exponential
wait. Capacity failures exhaust their own bounded wait and are not restarted."""

import asyncio
import json
import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from harbor.models.job.config import RetryConfig
from harbor.models.trial.result import ExceptionInfo
from harbor.trial.queue import TrialQueue
from harbor.trial.trial import Trial

import app
import trial_meta
import trial_retry
from runtime_paths import ROOT

sys.path.insert(0, str(ROOT / "checks/agentic/trials"))
from infra_errors import INFRA_ERRORS

RETRY = ["--max-retries", "3",
         "--retry-include", "EnvironmentUnsupportedError",
         "--retry-include", "HealthcheckError",
         "--retry-include", "ConflictError",
         "--retry-include", "DaytonaServiceUnavailableError",
         *[part for name in sorted(INFRA_ERRORS - {"ApiCapacityError"}) for part in ("--retry-include", name)]]


def _retry_window(command: list[str]) -> list[str]:
    """The retry flags as they appear in *command*, in order."""
    start = command.index("--max-retries")
    return command[start:start + len(RETRY)]


def _included(flags: list[str]) -> list[str]:
    """The names *flags* pass to `--retry-include`."""
    return [flags[i + 1] for i, part in enumerate(flags) if part == "--retry-include"]


class FlagsTest(unittest.TestCase):
    def test_flags_name_only_the_unusable_sandbox_and_the_infra_errors(self):
        flags = trial_retry.flags()
        self.assertEqual(RETRY, flags)
        self.assertEqual(3, trial_retry.MAX_RETRIES)
        # An include list of exactly these types: Harbor retries nothing else,
        # and its default exclusions (RewardFileNotFoundError among them) stand.
        self.assertEqual(
            ["EnvironmentUnsupportedError", "HealthcheckError", "ConflictError", "DaytonaServiceUnavailableError", *sorted(INFRA_ERRORS - {"ApiCapacityError"})],
            _included(flags))
        self.assertNotIn("--retry-exclude", flags)
        for verdict in ("AgentTimeoutError", "NonZeroAgentExitCodeError", "RewardFileNotFoundError"):
            self.assertNotIn(verdict, flags)
        # HTTP 504 is DaytonaTimeoutError, also the SDK's create deadline, which repeats.
        self.assertIn("DaytonaBadGatewayError", flags)
        self.assertNotIn("DaytonaTimeoutError", flags)

    def test_no_catch_all_reaches_the_include_list(self):
        # Harbor matches type(e).__name__ exactly, so a base class here would
        # match nothing, and an empty include list would retry everything.
        included = _included(trial_retry.flags())
        self.assertTrue(included)
        for broad in ("Exception", "BaseException", "Error", "ModalError",
                      "RuntimeError", "RewardFileNotFoundError",
                      "AgentTimeoutError", "VerifierTimeoutError"):
            self.assertNotIn(broad, included)


# Named like the Daytona SDK's errors for HTTP 502, 503 and 504. Harbor
# records type(e).__name__, so the name is all the retry decision sees.
class DaytonaBadGatewayError(Exception):
    pass


class DaytonaServiceUnavailableError(Exception):
    pass


class DaytonaTimeoutError(Exception):
    pass


class HealthcheckError(Exception):
    pass


class NonZeroAgentExitCodeError(Exception):
    pass


class _Trial:
    """One attempt that ends in *error*, or cleanly when it is None."""

    def __init__(self, config, error, trial_dir):
        self.config = config
        self.paths = SimpleNamespace(trial_dir=trial_dir)
        info = ExceptionInfo.from_exception(error) if error is not None else None
        self.result = SimpleNamespace(exception_info=info)

    def add_hook(self, event, hook):
        pass

    async def run(self):
        return self.result


class HarborRetryLoopTest(unittest.TestCase):
    """Harbor's own retry loop, given the runner's flags (AF-143)."""

    def run_trial(self, *errors):
        """Harbor's result for one trial whose attempt n ends in errors[n],
        and the number of attempts it made."""
        pending = list(errors)
        attempts = []
        work = Path(tempfile.mkdtemp())

        async def create(config):
            attempts.append(pending[len(attempts)])
            return _Trial(config, attempts[-1], work / f"attempt-{len(attempts)}")

        flags = trial_retry.flags()
        retry = RetryConfig(max_retries=int(flags[flags.index("--max-retries") + 1]),
                            include_exceptions=set(_included(flags)),
                            min_wait_sec=0, max_wait_sec=0)
        config = SimpleNamespace(trial_name="t", agent=SimpleNamespace(n_concurrent=None))
        with patch.object(Trial, "create", create):
            result = asyncio.run(
                TrialQueue(n_concurrent=1, retry_config=retry)._execute_trial_with_retries(config))
        return result, len(attempts)

    def test_failed_startup_healthcheck_gets_a_fresh_attempt(self):
        result, attempts = self.run_trial(HealthcheckError("incompatible host before agent start"), None)
        self.assertEqual(2, attempts)
        self.assertIsNone(result.exception_info)

    def test_permanent_healthcheck_errors_remain_bounded_failures(self):
        result, attempts = self.run_trial(*([HealthcheckError("invalid installation")] * 5))
        self.assertEqual(trial_retry.MAX_RETRIES + 1, attempts)
        self.assertEqual("HealthcheckError", result.exception_info.exception_type)

    def test_a_gateway_error_then_success_is_one_completed_trial(self):
        for error in (DaytonaBadGatewayError("Failed to get session command: bad gateway"),
                      DaytonaServiceUnavailableError("Failed to get session command")):
            with self.subTest(error=type(error).__name__):
                result, attempts = self.run_trial(error, None)
                self.assertEqual(2, attempts)
                self.assertIsNone(result.exception_info)

    def test_gateway_errors_on_every_attempt_fail_after_the_bound(self):
        gateway = [DaytonaBadGatewayError("Failed to get session command")] * 5
        result, attempts = self.run_trial(*gateway)
        self.assertEqual(trial_retry.MAX_RETRIES + 1, attempts)
        self.assertEqual("DaytonaBadGatewayError", result.exception_info.exception_type)

    def test_other_errors_are_not_retried(self):
        for error in (DaytonaTimeoutError("Sandbox failed to start within 600s"),
                      NonZeroAgentExitCodeError("exit 1")):
            with self.subTest(error=type(error).__name__):
                result, attempts = self.run_trial(error, None)
                self.assertEqual(1, attempts)
                self.assertEqual(type(error).__name__, result.exception_info.exception_type)


class BackoffTest(unittest.TestCase):
    def test_waits_double_from_five_minutes_to_twenty(self):
        # Harbor's formula: min_wait_sec * wait_multiplier ** attempt, capped.
        backoff = trial_retry.BACKOFF
        waits = [min(backoff["min_wait_sec"] * backoff["wait_multiplier"] ** attempt,
                     backoff["max_wait_sec"]) for attempt in range(trial_retry.MAX_RETRIES)]
        self.assertEqual([300.0, 600.0, 1200.0], waits)

    def test_with_backoff_keeps_the_rest_of_the_config(self):
        config = {"job_name": "j", "retry": {"max_retries": 1}}
        self.assertEqual(
            {"job_name": "j", "retry": {"max_retries": 1, **trial_retry.BACKOFF}},
            trial_retry.with_backoff(config))
        self.assertEqual({"max_retries": 1}, config["retry"])


class TrialRunRetryTest(unittest.TestCase):
    """`harbor run -c job.json`: trials, anti-cheat and no-op."""

    def setUp(self):
        def runtime_job(path, **_):
            return nullcontext(trial_meta.JOB_CONFIG_NAME)

        routing = patch.object(app.model_routes, "runtime_job", runtime_job)
        routing.start()
        self.addCleanup(routing.stop)
        self.work = Path(tempfile.mkdtemp())
        (self.work / trial_meta.JOB_CONFIG_NAME).write_text(
            json.dumps({"environment": {"type": "daytona"}}))
        (self.work / "tasks/a").mkdir(parents=True)
        (self.work / "tasks/a/task.toml").write_text("")
        self.commands = []
        real_stream, real_env = app._stream, app._harbor_env
        app._stream = lambda command, **_: self.commands.append(list(command)) or 0
        app._harbor_env = lambda meta: {}
        self.addCleanup(setattr, app, "_stream", real_stream)
        self.addCleanup(setattr, app, "_harbor_env", real_env)
        # The preflight never probes a real provider here (test_sandbox_provider covers it).
        preflight = patch.object(app, "_preflight", lambda meta, config, provider: provider)
        preflight.start()
        self.addCleanup(preflight.stop)

    def meta(self, kind):
        extra = {"task_path": "tasks/a"} if kind == trial_meta.NOOP else {}
        analyze = kind in trial_meta.TABLE_KINDS
        return trial_meta.build_meta(
            kind=kind, repo="scaleapi/rsi-benchmark", run_id="1", pr_number="1",
            head_sha="f" * 40, tasks=["tasks/a"], agents=[{"agent": "oracle", "model": ""}],
            trials=[1], analyze=analyze,
            analyze_model="anthropic/claude-sonnet-4-5" if analyze else "",
            base_ref="main", **extra)

    def test_every_run_kind_asks_harbor_to_retry_with_backoff(self):
        for kind in (trial_meta.RUN, trial_meta.CHEAT, trial_meta.NOOP):
            with self.subTest(kind=kind):
                self.commands.clear()
                app._harbor_run(self.work, self.meta(kind))
                self.assertEqual(1, len(self.commands))
                command = self.commands[0]
                self.assertEqual(["harbor", "run", "-y"], command[:3])
                self.assertEqual(RETRY, _retry_window(command))
                config = json.loads((self.work / trial_meta.JOB_CONFIG_NAME).read_text())
                self.assertEqual(trial_retry.BACKOFF, config["retry"])
                self.assertEqual("daytona", config["environment"]["type"])


class CalibrationRetryTest(unittest.TestCase):
    """`harbor run -p ...`: baseline, /calibration and /reference."""

    def setUp(self):
        self.commands = []
        self.work = Path(tempfile.mkdtemp())
        (self.work / "tasks/example").mkdir(parents=True)
        (self.work / "tasks/example/task.toml").write_text("", encoding="utf-8")

        def stream(command, *, cwd, env, log):
            if len(command) > 1 and command[1] == "tools/trial-runner/baseline_run.py":
                command = ["harbor", *command[2:]]
            self.commands.append(list(command))
            if command[0] == "python3" and command[2] in ("prepare", "prepare-replay"):
                prepared = Path(command[4 if command[2] == "prepare" else 5])
                prepared.mkdir(parents=True, exist_ok=True)
                (prepared / "task.toml").write_text("", encoding="utf-8")
            return 0

        real_stream, real_env = app._stream, app._harbor_env
        app._stream = stream
        app._harbor_env = lambda meta: {}
        self.addCleanup(setattr, app, "_stream", real_stream)
        self.addCleanup(setattr, app, "_harbor_env", real_env)

    def test_both_calibration_phases_carry_the_retry_flags(self):
        meta = trial_meta.build_meta(
            kind=trial_meta.CALIBRATION, repo="scaleapi/rsi-benchmark", run_id="1",
            pr_number="1", head_sha="f" * 40, tasks=["tasks/example"],
            agents=[{"agent": "oracle", "model": ""}], trials=[1], analyze=False,
            analyze_model="", base_ref="main", task_path="tasks/example",
            calibration_runs=[{"run": 1, "seed": 7}],
        )
        app._calibrate(self.work, meta)
        harbor = [c for c in self.commands if c[0] == "harbor"]
        self.assertEqual(2, len(harbor))
        for command in harbor:
            self.assertEqual(RETRY, _retry_window(command))
        # The judge is not a trial; harbor analyze takes no retry flags.
        self.assertFalse(any(c[:2] == ["harbor", "analyze"] for c in self.commands))


if __name__ == "__main__":
    unittest.main()
