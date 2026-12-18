#!/usr/bin/env python3
"""Modal app that hosts long agent and cheat trials off the GitHub runner.

A hosted GitHub Actions job is killed at six hours. Three of the four reference
tasks need more than that (`agent-swarm-optimization` alone is 8h of agent plus
4h of verifier), so `/run` and `/cheat` could never accept a reference-class
task while `harbor run` lived on the runner. The compute was always on Modal;
only the orchestrating process was pinned to a runner that dies.

This moves that process here. `run_job` owns one `harbor run` from start to
finish, synthesizes the same per-trial result files the workflow used to write,
optionally runs `harbor analyze`, publishes everything to a volume, and then
fires a `repository_dispatch` so the workflow wakes back up and posts results.

Knowing the job is over is the part that has to be reliable, so there are three
independent signals rather than one hopeful webhook:

1. `run_job` reports its own outcome, success or handled failure.
2. `reconcile` runs every 15 minutes, polls the spawned call, and reports for any
   job whose function died without reporting — a Modal timeout, an OOM kill, a
   crash, or a callback that could not reach GitHub.
3. `status.json` on the volume records the last known state of every job, so a
   human can always see where a run got to.

The same 15-minute pass reaps legacy Modal sandboxes whose run is gone
(`reaper.py`). All jobs additionally delete their exactly labeled sandboxes
on both providers at completion and retry failed cleanup in reconciliation.
Daytona sandboxes have a thirteen-hour wall-clock TTL, which also
bounds the lifetime of an abandoned sandbox.

When Modal loses the machine under a function it starts the function again on
the same input. `run_job` sees its own earlier start and reports the lost run,
rather than paying for every trial a second time.

Deploy with `modal deploy tools/trial-runner/app.py -e inference-optimization-1`; see
`docs/private/tools/trial-runner.md` for the secrets it expects.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import tomllib
import traceback
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import modal

import environment_kwargs
import gpu_environment
import job_archive
import task_policy
import reaper
import relay_token
import trial_meta
import publication
import model_routes
import peek
import provider_fallback
import spot_gpus
import status_comment
import trial_retry
import work_checkpoint
import xai_queue
from runtime_paths import ROOT

# Loaded by path, as model_routes loads its adapter: the image carries it under
# ROOT, and the checkout keeps it beside the workflows that also run it.
_scrub_spec = importlib.util.spec_from_file_location(
    "io1_scrub_harbor_secrets", ROOT / ".github/scripts/shared/scrub_harbor_secrets.py")
scrub = importlib.util.module_from_spec(_scrub_spec)
_scrub_spec.loader.exec_module(scrub)
# Pages incident.io on a terminal infra failure; the workflows run the same file.
_alerts_spec = importlib.util.spec_from_file_location(
    "io1_incident_io", ROOT / "tools/alerts/incident_io.py")
incident_io = importlib.util.module_from_spec(_alerts_spec)
_alerts_spec.loader.exec_module(incident_io)
# Pages only for a burst: one PR's failure is sent as degraded.
_burst_spec = importlib.util.spec_from_file_location(
    "io1_alert_burst", ROOT / "tools/alerts/burst.py")
burst = importlib.util.module_from_spec(_burst_spec)
_burst_spec.loader.exec_module(burst)
# Trial timelines live with their scoring prompt and wrapper task template
# under tools/trial-timeline; the image carries that directory under ROOT too.
sys.path.insert(0, str(ROOT / "tools/trial-timeline"))
from timeline import models as timeline_models  # noqa: E402
from timeline import pipeline as timeline_pipeline  # noqa: E402
from timeline import runlog as timeline_runlog  # noqa: E402

# Names, paths and the job deadline are the workflow-facing contract and live in
# trial_meta; what is left here is how this app runs.
APP_NAME = os.environ.get("IO1_WORKER_APP") or trial_meta.APP_NAME
if APP_NAME != trial_meta.APP_NAME and APP_NAME != trial_meta.worker_app_name(os.environ.get("IO1_PIPELINE_RELEASE", "")):
    raise ValueError("worker deployment app does not match its release")
HARBOR_OUTPUT_DIR = trial_meta.HARBOR_OUTPUT_DIR

JOBS_MOUNT = "/jobs"
WORK_DIR = "/root/work"
WORK_MOUNT = "/private-work"

_PINS = ROOT / ".github/config/runtime-requirements.txt"
ANALYZE_RUBRIC = "checks/agentic/trial-analysis.toml"
ANALYZE_CONCURRENCY = "5"
# The judge runs in a sandbox of its own, whose setup times out now and then
# ("AgentSetupTimeoutError: Agent setup timed out after 360.0 seconds") -- once
# in twelve trials, twice in a day. Its verdict is then an error, which blocks
# the trajectory gate, and recovering used to mean buying the trials again.
# Judging just that trial again costs cents.
ANALYZE_RETRIES = 2
# Trial timelines of a `/run`, `/light` or calibration rollout: one scoring
# session per task (and commit) on Claude Code (`timeline_agent` and
# `timeline_model` in harbor-run-defaults), at TIMELINE_EFFORT, then code
# alone over every trial (tools/trial-timeline).
TIMELINE_CONCURRENCY = ANALYZE_CONCURRENCY
TIMELINE_EFFORT = "high"
TIMELINE_JOBS_DIR = "timeline-jobs"
# Each task's scoring document, cached by task and head SHA on the jobs volume
# so a backfill or /peek of the same commit runs no second session. Not a
# run-id directory, so the archiver never takes it.
TIMELINE_SCORING_DIR = "timeline-scoring"
# The `rsi.kind` of every scoring session's wrapper sandboxes, post-run and
# backfill alike, so /peek never lists them as trials and a cleanup by kind
# tells them from the job's agent sandboxes.
TIMELINE_SANDBOX_KIND = "timeline"
# Kept for publication, cleanup and the callback after the scoring session.
TIMELINE_RESERVE_SEC = 30 * 60
# A scoring session with less time than this left is skipped (the timelines
# then fall back to X = reward) rather than cut off.
TIMELINE_MIN_PASS_SEC = 10 * 60
# Reading the agent's own measurements (Jev and Claude) starts no later than
# this before the reserve; a trial left unread says so, and a backfill reads it.
TIMELINE_OWN_MIN_SEC = 10 * 60
# The backfill function's own ceiling: one scoring session, bounded by the
# wrapper task's 30-minute agent timeout plus sandbox setup and verification,
# then the deterministic build.
TIMELINE_FUNCTION_TIMEOUT_SEC = 90 * 60
# Trusted tooling from the bundle, not a copy of the policy kept here: whether a
# no-op run passes the gate stays reviewable in the repo.
NOOP_VERDICT_SCRIPT = "checks/agentic/trials/noop_verdict.py"
CALIBRATE_SCRIPT = "tools/baseline-calibration/calibrate.py"
# The job config a GPU no-op's on-demand attempt runs: the staged one, on Modal.
NOOP_MODAL_CONFIG_NAME = "job-modal.json"
# The provider the no-op's kept attempt ran on, for its verdict. Not published.
NOOP_PROVIDER_NAME = ".noop-provider"
# Sandbox fallback (provider_fallback). Each follow-up job gets job<suffix>.json
# and harbor-run<suffix>.log. A follow-up starts only with time for a whole
# trial: the agent and verifier timeouts, FOLLOWUP_MARGIN_SEC for sandbox
# setup and collection, and FOLLOWUP_ANALYSIS_SEC for the judge and timelines.
FOLLOWUP_MARGIN_SEC = 30 * 60
FOLLOWUP_ANALYSIS_SEC = 60 * 60
# Harbor's verifier timeout when a task sets none.
HARBOR_VERIFIER_TIMEOUT_SEC = 600
# Trials the merge leaves out of the results, moved out of HARBOR_OUTPUT_DIR.
REPLACED_TRIALS_DIR = "replaced-trials"

# How often the legacy xAI queue is drained (see xai_queue).
DISPATCH_EVERY_MIN = 1
DISPATCH_ENVIRONMENT = "inference-optimization-1"
# Replaces Queued on the sticky comment of a job dropped because its PR closed.
DROPPED_LINE = "Dropped: the PR closed before these trials started."

RECONCILE_EVERY_MIN = 15
RECONCILE_TIMEOUT_SEC = 15 * 60
# A pass stops starting runs after this, and stops archiving after the second
# mark, so the reaper still runs and the pass ends before Modal cancels it. One
# run already started can overrun by up to `reconcile_job`'s own timeout.
RECONCILE_RUNS_SEC = 7 * 60
RECONCILE_SWEEP_UNTIL_SEC = 11 * 60
# Where each tier of the last pass stopped, so the next pass starts after it.
RECONCILE_CURSOR_DICT = "io1-trial-reconcile-cursor"
RECONCILE_TIERS = ("owed", "forget")
# A job registered by the workflow but never spawned (the runner died between
# the two calls) is failed after this long. A job the dispatcher was handing to
# Modal is measured from `dispatching_at` instead, since it may have queued for
# days first. A queued job has no clock at all.
SPAWN_GRACE_SEC = 30 * 60
# Keep reported jobs around briefly so `status` can still explain a recent run.
RETAIN_REPORTED_SEC = 7 * 24 * 60 * 60
# Private raw checkpoints expire separately from published result archival.
RETAIN_PRIVATE_WORK_SEC = 14 * 24 * 60 * 60
# Published evidence moves to numbered archive volumes; the working volume
# retains active jobs and jobs whose publication still needs recovery.
# Terminate Harbor sandboxes whose run is gone (see reaper.py). False keeps the
# sweep logging what it would reap, without touching anything.
REAP_SANDBOXES = True
# What the PR is told to do about a run Modal lost, by kind.
START_AGAIN = {
    trial_meta.RUN: "Comment `/run trials` to start the trials again.",
    trial_meta.CHEAT: "Comment `/run anti-cheat` to start the anti-cheat trials again.",
    trial_meta.REFERENCE: "Comment `/reference` to run the reference again.",
    trial_meta.CALIBRATION: "Comment `/run baseline` to start the calibration again.",
    trial_meta.NOOP: "A maintainer can start it again by running the No-op Validation "
                     "workflow for this PR.",
}

GITHUB_API = "https://api.github.com"
NOTIFY_ATTEMPTS = 4
# Fired during preflight to prove the App may actually dispatch. No workflow
# listens for this type, so an unmatched event starts nothing.
PREFLIGHT_EVENT_TYPE = "trial-runner-preflight"

# Credentials the run cannot proceed without, checked before anything expensive.
REQUIRED_CREDENTIALS = (
    # Modal hosts the runner; Daytona hosts the trial sandboxes.
    ("DAYTONA_API_KEY", "io1-trial-runner-daytona"),
    ("MODAL_TOKEN_ID", "io1-trial-runner-modal"),
    ("MODAL_TOKEN_SECRET", "io1-trial-runner-modal"),
    # Model calls go through OpenRouter, except Grok, which goes to xAI.
    ("OPENROUTER_API_KEY", "io1-trial-runner-openrouter"),
    ("XAI_API_KEY", "io1-trial-runner-xai"),
    ("GROK_LATEST_MODEL", "io1-trial-runner-xai"),
    # Grok Build gets a run-scoped relay token minted from this key ring. HDE
    # keeps one ring per environment; this secret holds the production ring
    # only. A staging capture uses a temporary, separate secret.
    ("XAI_RELAY_TOKEN_KEYS", "io1-trial-runner-xai"),
    # Minted into an installation token to fire the callback, hours from now.
    ("APP_ID", "io1-trial-runner-github"),
    ("APP_PRIVATE_KEY", "io1-trial-runner-github"),
)
# Checked only while the registry's xai.relay flag is on, so this code can
# deploy before the Modal secret holds the key ring without failing every job.
RELAY_CREDENTIALS = frozenset({"XAI_RELAY_TOKEN_KEYS"})
# Read by the runner itself; Harbor never needs them, so they never reach it.
# The timeline's own model keys (Jev and Claude, for the agent's own measurements).
TIMELINE_MODEL_ENV = timeline_models.KEY_ENVS
# The incident.io source (Modal secret io1-trial-runner-incident) pages on-call
# when the runner loses a run or cannot report one. Optional: blank, a page is a no-op.
INCIDENT_ENV = ("IO1_INCIDENT_SOURCE_ID", "IO1_INCIDENT_TOKEN")
RUNNER_ONLY_ENV = ("XAI_RELAY_TOKEN_KEYS", "GROK_LATEST_MODEL", *TIMELINE_MODEL_ENV, *INCIDENT_ENV)
# Harbor fills `${NAME}` in a task's env tables from its own environment, which
# starts as this container's. A task.toml may not name any of these there. The
# list lives in environment_kwargs, which the static check also reads. The
# union keeps a credential added here protected before it is listed there.
PROTECTED_TASK_ENV = environment_kwargs.PROTECTED_TASK_ENV | {
    name for name, _ in REQUIRED_CREDENTIALS} | set(RUNNER_ONLY_ENV)
PROTECTED_TASK_ENV_PREFIXES = environment_kwargs.PROTECTED_TASK_ENV_PREFIXES
# The real model behind grok-latest is never published. The relay rewrites it
# to the alias in every response; the backstop rewrites what the relay missed
# before the judge reads the trials and again before anything is published.
HIDDEN_MODEL_ENV = "GROK_LATEST_MODEL"
HIDDEN_MODEL_ALIAS = "grok-latest"
# Starts every line of the backstop's notice to the PR. The workflows show a
# succeeded run only the detail lines that start with it.
NOTICE_PREFIX = "Hidden-model backstop: "
# Harbor masks secrets in an agent's env, but saves its kwargs as they are in
# each trial's config.json, and Terminus-2's key is in kwargs.llm_kwargs. The
# backstop rewrites the value of each of these to [REDACTED] as well.
# The relay tokens minted for this container's job. Grok Build has one in its
# sandbox env, so an agent can print it; the backstop and the failure detail
# redact each one, as they redact REDACTED_CREDENTIALS. Saved privately for
# recovery before use, and still redacted when revocation failed, since the
# token then stays valid until it expires.
_minted_tokens: set[str] = set()
# When this container's run_job began. Modal's function timeout counts from it,
# and a no-op's spot attempts share what is left (see _noop_on_spot).
_job_started: float | None = None
# That function's timeout; the timeline scoring session is bounded by what is left of it.
_job_timeout_sec: float = trial_meta.FUNCTION_TIMEOUT_SEC
REDACTED_CREDENTIALS = tuple(
    name for name, _ in REQUIRED_CREDENTIALS if name != HIDDEN_MODEL_ENV) + (
    "HARBOR_READ_TOKEN", *TIMELINE_MODEL_ENV, *INCIDENT_ENV)

_HARBOR_TOKEN = os.environ.get("HARBOR_READ_TOKEN", "")
_HARBOR_AUTH = [modal.Secret.from_dict({
    "GIT_CONFIG_COUNT": "1",
    "GIT_CONFIG_KEY_0": f"url.https://x-access-token:{_HARBOR_TOKEN}@github.com/polymath-ai-labs/polymath-harbor.insteadOf",
    "GIT_CONFIG_VALUE_0": "https://github.com/polymath-ai-labs/polymath-harbor",
})] if _HARBOR_TOKEN else []

IMAGE = (
    modal.Image.debian_slim(python_version="3.12")
    # zstd: the backstop searches .zst output with it; without it they are withheld.
    .apt_install("git", "zstd")
    .env({"IO1_DEPLOYED_RELEASE": os.environ.get("IO1_PIPELINE_RELEASE", ""),
          "IO1_WORKER_APP": os.environ.get("IO1_WORKER_APP", ""),
          "IO1_PIPELINE_RELEASE": os.environ.get("IO1_PIPELINE_RELEASE", "")})
    .pip_install_from_requirements(str(_PINS), secrets=_HARBOR_AUTH)
    # Distrust the emSign roots and AAA Certificate Services in every trust store
    # (October 2026 emSign intermediate compromise). Runs after the last install.
    .add_local_file(str(Path(__file__).with_name("drop_distrusted_roots.py")),
                    "/tmp/drop_distrusted_roots.py", copy=True)
    .run_commands("python3 /tmp/drop_distrusted_roots.py && rm /tmp/drop_distrusted_roots.py")
    # Every sibling module the functions import has to be listed. One that is
    # missing imports fine in tests and on a laptop, and fails only on Modal --
    # at the start of a paid job.
    .add_local_file(str(_PINS.parent.parent / "harbor-run-defaults.yml"), "/opt/io1/.github/harbor-run-defaults.yml")
    .add_local_dir(str(_PINS.parent), "/opt/io1/.github/config")
    .add_local_dir(str(_PINS.parents[2] / "checks/agentic/trials"), "/opt/io1/checks/agentic/trials")
    .add_local_dir(str(_PINS.parents[1] / "scripts/shared"), "/opt/io1/.github/scripts/shared")
    .add_local_dir(str(_PINS.parents[2] / "tools/alerts"), "/opt/io1/tools/alerts",
                   ignore=["**/__pycache__", "**/test_*.py"])
    .add_local_dir(str(_PINS.parents[2] / "tools/trial-timeline"), "/opt/io1/tools/trial-timeline",
                   ignore=["**/__pycache__", "**/test_*.py"])
    .add_local_python_source("trial_meta", "environment_kwargs", "reaper", "model_routes", "publication", "job_archive", "runtime_paths", "relay_token", "task_policy", "sandbox_cleanup", "workflow_cleanup", "reference_solution", "spot_gpus", "trial_retry", "gpu_environment", "work_checkpoint", "peek", "xai_queue", "status_comment", "worker_lifecycle", "provider_fallback")
)

SECRETS = [
    modal.Secret.from_name("io1-trial-runner-modal"),
    modal.Secret.from_name("io1-trial-runner-daytona"),
    modal.Secret.from_name("io1-trial-runner-openrouter"),
    modal.Secret.from_name("io1-trial-runner-xai"),
    modal.Secret.from_name("io1-trial-runner-github"),
    # IO1_TIMELINE_AWS_ACCESS_KEY_ID, IO1_TIMELINE_AWS_SECRET_ACCESS_KEY (Bedrock invoke only)
    # and IO1_TIMELINE_JEV_KEY; runner-only (RUNNER_ONLY_ENV).
    modal.Secret.from_name("io1-trial-runner-timeline-models"),
    # IO1_INCIDENT_SOURCE_ID and IO1_INCIDENT_TOKEN; runner-only (RUNNER_ONLY_ENV).
    modal.Secret.from_name("io1-trial-runner-incident"),
]

app = modal.App(APP_NAME)
volume = modal.Volume.from_name(trial_meta.VOLUME_NAME, create_if_missing=True)
work_volume = modal.Volume.from_name(trial_meta.WORK_VOLUME_NAME, create_if_missing=True, version=2)
runs = modal.Dict.from_name(trial_meta.DICT_NAME, create_if_missing=True)
reconcile_cursor = modal.Dict.from_name(RECONCILE_CURSOR_DICT, create_if_missing=True)
# {"<dependency>:<subject>": time}: which PRs or jobs each dependency failed for
# lately (tools/alerts/burst.py). The collecting workflow's trial alerts write it too.
alert_window = modal.Dict.from_name(burst.WINDOW_DICT, create_if_missing=True)


def _now() -> float:
    return time.time()


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _log(message: str) -> None:
    print(f"[{_stamp()}] {message}", flush=True)


# --------------------------------------------------------------------------- #
# Running one job
# --------------------------------------------------------------------------- #


@app.function(
    image=IMAGE,
    timeout=trial_meta.FUNCTION_TIMEOUT_SEC,
    volumes={JOBS_MOUNT: volume, WORK_MOUNT: work_volume},
    secrets=SECRETS,
    cpu=2.0,
    memory=8192,
    # A trial costs real money and is not idempotent; never silently re-run one.
    retries=0,
    # retries=0 does not cover Modal reclaiming a preemptible machine: it then
    # starts the function again on the same input. In the week to 2026-10-05,
    # twelve of the sixteen jobs that ran past two hours were restarted that
    # way, each from scratch. Non-preemptible capacity costs 3x the CPU and
    # memory list price -- about $0.47 an hour for this 2-core, 8 GiB
    # orchestrator, against the sandboxes and model calls a restart repeats.
    nonpreemptible=True,
)
def run_job(run_id: str) -> dict[str, Any]:
    """Run one staged job to completion and report back to GitHub.

    One function serves every kind -- `/run`, `/cheat` and no-op validation --
    because they differ only in the harbor config the workflow staged and in
    what counts as a result. Both live in trial_meta.
    """
    global _job_started
    # Modal's timeout counts from here; a no-op's attempts share what is left.
    _job_started = _now()
    volume.reload()
    job_dir = Path(JOBS_MOUNT) / run_id
    meta = trial_meta.load_meta(job_dir / trial_meta.META_NAME)
    trial_meta.check_worker_release(meta, os.environ.get("IO1_DEPLOYED_RELEASE", ""))
    call_id = modal.current_function_call_id() or ""
    _log(f"job {run_id} ({meta['kind']}) starting, call {call_id}")

    # Modal can still lose a machine, and then starts the job again from the
    # top. Harbor would begin every trial afresh, so report the lost run instead.
    earlier = _earlier_start(run_id)
    if earlier is not None:
        return _report_lost_run(run_id, job_dir, meta, call_id, earlier)

    # Before the expensive part: a missing secret should cost seconds, not hours.
    _require_credentials(meta["repo"])

    work = _unpack(job_dir, meta)
    _minted_tokens.clear()
    checkpoint = work_checkpoint.Writer(work_volume, _log) if meta.get("modal_app") else None
    if checkpoint:
        _save_recovery_context(work)
        checkpoint.start()
    _record(run_id, status="running", call_id=call_id, started_at=_now())
    _write_status(job_dir, {"state": "running", "call_id": call_id, "at": _stamp()})

    _record(run_id, sandbox_cleanup_pending=True)

    status = trial_meta.FAILED
    detail = ""
    harbor_exit: int | None = None
    # The runner itself failed (not the trials, not the task): page once reported.
    runner_failed = False
    # Every path the backstop holds back, by path, so the PR is told each once.
    held = scrub.Held()
    try:
        if meta["kind"] in trial_meta.CALIBRATION_KINDS:
            # Driven by flags per repetition rather than by one JobConfig.
            harbor_exit = _calibrate(work, meta)
        else:
            harbor_exit = _harbor_run(work, meta)
        _synthesize_results(work, meta, harbor_exit)
        if meta["analyze"]:
            # The judge is a third party: it reads the trials only after a
            # backstop pass that completed. It reads them in place, so a file
            # the pass could neither clean nor delete (held.kept) fails the
            # pass for it; publish still leaves that file out.
            if _backstop(work, meta, held=held) and not held.kept:
                _harbor_analyze(work, meta)
                _trial_timelines(work, meta)
            else:
                _log("analysis skipped: backstop failed")
        if harbor_exit == 0:
            status = trial_meta.SUCCEEDED
        else:
            detail = f"harbor run exited {harbor_exit}"
    except spot_gpus.OutOfTime as exc:
        detail = str(exc)
        runner_failed = True
        _log(f"job {run_id} failed: {detail}")
    except Exception as exc:
        # Publish and report even so: a job that dies silently is the failure
        # mode this whole design exists to remove.
        # A task.toml that templates a runner credential is the task's fault.
        runner_failed = not isinstance(exc, environment_kwargs.TaskEnvError)
        # An exception message can quote the hidden model's real ID or a key.
        detail = _scrub_detail(traceback.format_exc(limit=8))
        _log(f"job {run_id} failed: {detail}")
        if meta["kind"] == trial_meta.NOOP:
            # The PR shows this detail; a no-op's never names the GPU kind.
            detail = spot_gpus.neutral_detail(detail)
    finally:
        if checkpoint:
            checkpoint.finish()
        _record(run_id, sandbox_cleanup_ready=True)
        _cleanup_sandboxes(meta)
        # Whatever happened above, nothing is published before this.
        complete = _backstop(work, meta, held=held)

    try:
        dropped = _publish(work, job_dir, meta, complete, held)
    except Exception:
        # Publication can fail after successful evaluation (for example when
        # the result volume exhausts its inodes). Still deliver a terminal
        # infrastructure failure rather than leaving the PR marked running.
        detail = "Result publication failed:\n" + _scrub_detail(traceback.format_exc(limit=8))
        _log(f"job {run_id}: {detail}")
        status = trial_meta.FAILED
        runner_failed = True
        dropped = 0
    notice = _withheld_notice(complete=complete, withheld=len(held.withheld()), dropped=dropped)
    # First, since the callback truncates the detail.
    detail = "\n".join(filter(None, [notice, detail]))
    result = {
        "run_id": run_id,
        "kind": meta["kind"],
        "status": status,
        "detail": detail,
        "harbor_exit": harbor_exit,
        "call_id": call_id,
        "finished_at": _stamp(),
    }
    _write_status(job_dir, {"state": status, **result})
    _notify(run_id, meta, status=status, detail=detail, call_id=call_id,
            source=trial_meta.BY_FUNCTION)
    if runner_failed:
        _page_outage("trial-runner", meta, "io1 trial runner job failed", detail)
    _log(f"job {run_id} finished: {status}")
    return result


def _cleanup_sandboxes(meta: dict[str, Any]) -> None:
    """Bound provider calls; keep failed cleanup pending without changing the verdict."""
    _record(str(meta["run_id"]), sandbox_cleanup_pending=_delete_sandboxes(meta))


def _sandbox_kinds(meta: dict[str, Any]) -> list[str]:
    """The `rsi.kind` labels a job's cleanup deletes: its own and, for a /run
    job, its post-run timeline passes' (TIMELINE_SANDBOX_KIND)."""
    kind = meta.get("sandbox_kind", meta["kind"])
    if meta["kind"] == trial_meta.RUN and kind != TIMELINE_SANDBOX_KIND:
        return [kind, TIMELINE_SANDBOX_KIND]
    return [kind]


def _delete_sandboxes(meta: dict[str, Any]) -> bool:
    """Delete the job's labeled sandboxes on both providers; True if any remain."""
    pending = False
    for kind in _sandbox_kinds(meta):
        for provider in ("modal", "daytona"):
            try:
                with tempfile.TemporaryDirectory(prefix="sandbox-cleanup-") as directory:
                    code = _stream(
                        [sys.executable, str(Path(__file__).with_name("sandbox_cleanup.py")),
                         meta["repo"], str(meta["run_id"]), kind, provider],
                        cwd=Path(directory), env=dict(os.environ),
                        log=Path(directory) / "cleanup.log", timeout_sec=60, cleanup_sec=5,
                    )
                pending = pending or code != 0
            except Exception as exc:
                pending = True
                _log(f"{provider} {kind} sandbox cleanup pending: {type(exc).__name__}")
    return pending


def _earlier_start(run_id: str) -> dict[str, Any] | None:
    """The job's tracking entry, if a container has already started it.

    `submit.py` registers every job without a start, and `run_job` records one
    just before Harbor runs. A start already there means Modal is running the
    same input a second time.
    """
    try:
        entry = runs.get(run_id)
    except Exception as exc:
        # Unknown is not evidence of a restart; run as a first start would.
        _log(f"could not read the tracking entry for {run_id}: {exc}")
        return None
    if isinstance(entry, dict) and entry.get("started_at"):
        return entry
    return None


def _report_lost_run(
    run_id: str,
    job_dir: Path,
    meta: dict[str, Any],
    call_id: str,
    earlier: dict[str, Any],
) -> dict[str, Any]:
    """Report the run Modal lost, rather than run the job a second time.

    Its Harbor went with the machine without stopping its sandboxes; the
    reaper ends them once this is reported and the finish grace has passed.
    """
    elapsed = max(0.0, _now() - float(earlier["started_at"]))
    ran = f"{elapsed / 3600:.1f} h" if elapsed >= 3600 else f"{elapsed / 60:.0f} min"
    _log(f"job {run_id} already started {ran} ago, on a machine Modal has since "
         "lost; reporting that instead of running it again")
    if earlier.get("reported"):
        # It reported before the machine went. Another callback would only
        # post the same results a second time.
        return {"run_id": run_id, "kind": meta["kind"], "status": earlier.get("status"),
                "detail": "already reported", "call_id": call_id}
    recorded = _recorded_status(run_id)
    if recorded:
        # Preserve either completed results or an already-recorded loss.
        status = recorded["status"]
        detail = recorded["detail"] if recorded.get("worker_lost") else (
            "the job finished and published its results, but Modal lost its "
            "machine before it reported\n" + (recorded.get("detail") or "")
        ).strip()
    else:
        status = trial_meta.FAILED
        recovered = _recover_work(run_id, meta)
        detail = (
            f"Modal lost the machine running this job {ran} in and started the "
            "job again from the beginning. The restart was stopped rather than "
            "run everything a second time. "
            + recovered + " "
            + START_AGAIN.get(meta["kind"], "")
        ).strip()
        # The stopped attempt is terminal even when only partial evidence was
        # recovered. Preserve its cause separately so retries neither recover
        # twice nor describe it as a normally completed trial.
        _write_status(job_dir, {"state": status, "status": status, "run_id": run_id,
                                "worker_lost": True, "detail": detail, "call_id": call_id,
                                "finished_at": _stamp()})
    _notify(run_id, meta, status=status, detail=detail, call_id=call_id,
            source=trial_meta.BY_FUNCTION)
    if not recorded:
        # After the callback, so a slow alert never delays the Fellow.
        _page_outage("trial-runner", meta, "io1 trial runner lost a run", detail)
    return {
        "run_id": run_id,
        "kind": meta["kind"],
        "status": status,
        "detail": detail,
        "harbor_exit": None,
        "call_id": call_id,
        "finished_at": _stamp(),
    }


def _require_credentials(repo: str) -> None:
    """Fail in seconds rather than after twelve hours of billed compute.

    The callback credential is checked by actually minting a token: an App id
    that is wrong, or a private key that does not parse, is otherwise only
    discovered at the very end, when the results exist but nothing can announce
    them and a human has to go fishing on the volume.
    """
    relay = model_routes.relay_enabled()
    missing = [
        f"{name} (Modal secret {secret})"
        for name, secret in REQUIRED_CREDENTIALS
        if (relay or name not in RELAY_CREDENTIALS) and not os.environ.get(name, "").strip()
    ]
    if missing:
        raise RuntimeError(
            "the trial runner is missing credentials: "
            + "; ".join(missing)
            + ". See docs/private/tools/trial-runner.md."
        )
    if relay:
        try:
            relay_token.load_keys(os.environ["XAI_RELAY_TOKEN_KEYS"])
        except ValueError:
            # `from None`, and no parser message: a malformed ring can put part
            # of a key where the message expects a key id.
            raise RuntimeError(
                "XAI_RELAY_TOKEN_KEYS (Modal secret io1-trial-runner-xai) is not a "
                "key ring: it must be comma-separated kid:base64 pairs of 32-byte "
                "keys with unique ids, current key first. See "
                "docs/private/tools/trial-runner.md."
            ) from None
    try:
        token = _installation_token(repo)
    except Exception as exc:
        raise RuntimeError(
            f"the GitHub App credentials in the io1-trial-runner-github Modal "
            f"secret cannot mint an installation token for {repo} "
            f"({type(exc).__name__}: {exc}). Refusing to start a job that "
            "could not be reported. See docs/private/tools/trial-runner.md."
        ) from exc

    # Minting a token only proves the key parses. Firing the callback needs the
    # App to hold `contents: write` on the repository, and a 403 for that would
    # otherwise surface only at the end -- after the whole run had been billed,
    # with the reconciler then retrying a call that can never succeed.
    try:
        _api(
            "POST",
            f"/repos/{repo}/dispatches",
            token=token,
            body={
                "event_type": PREFLIGHT_EVENT_TYPE,
                # The real shape, not an empty object: GitHub caps a payload at
                # ten top-level properties and rejects a wider one with a bare
                # 422. An empty probe passes that check vacuously, which is how
                # an over-wide payload reached a real run.
                "client_payload": trial_meta.preflight_payload(),
            },
        )
    except Exception as exc:
        raise RuntimeError(
            f"the GitHub App can mint a token for {repo} but cannot fire a "
            f"repository_dispatch ({type(exc).__name__}: {exc}). That endpoint "
            "needs the App to have `contents: write`, and rejects a payload "
            "wider than ten top-level properties with the same bare 422. "
            "Refusing to start a job whose result could not be reported. See "
            "docs/private/tools/trial-runner.md."
        ) from exc
    _log("credentials check passed: token minted and dispatch accepted")


def _unpack(job_dir: Path, meta: dict[str, Any]) -> Path:
    """Restore the repo bundle the workflow staged, and check it lines up."""
    if meta.get("modal_app"):
        work_volume.reload()
        work = work_checkpoint.work_path(WORK_MOUNT, str(meta["run_id"]))
        # A missing registry entry must never erase a previous attempt's files.
        if work.exists():
            raise RuntimeError("durable working directory already exists; recover it instead of rerunning")
    else:
        work = Path(WORK_DIR)
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    bundle = job_dir / trial_meta.BUNDLE_NAME
    if not bundle.exists():
        raise FileNotFoundError(f"no {trial_meta.BUNDLE_NAME} staged for job {meta['run_id']}")
    with tarfile.open(bundle) as archive:
        archive.extractall(work, filter="data")
    # Before Harbor builds the images: every val.sh run then records itself for
    # the trial timeline. Every kind gets it, so a commit's jobs share one image.
    for task in meta["tasks"]:
        if (work / task).is_dir() and timeline_runlog.instrument(work / task):
            _log(f"{task}: val.sh records its runs in {timeline_runlog.LOG_DIR}/{timeline_runlog.LOG_NAME}")
    expected = trial_meta.job_name(meta)
    staged_config = job_dir / trial_meta.JOB_CONFIG_NAME
    if not staged_config.exists():
        # Calibration drives harbor by flags per repetition, so it stages no
        # config; inventing one it never reads would only be a lie in the logs.
        if meta["kind"] not in trial_meta.CALIBRATION_KINDS:
            raise FileNotFoundError(
                f"no {trial_meta.JOB_CONFIG_NAME} staged for {meta['kind']} job "
                f"{meta['run_id']}"
            )
        for task in meta["tasks"]:
            if not (work / task).is_dir():
                raise FileNotFoundError(f"task {task} is absent from the bundle")
        _log(f"unpacked bundle for {expected}: {len(meta['tasks'])} task(s)")
        return work

    shutil.copy(staged_config, work / trial_meta.JOB_CONFIG_NAME)

    # A job_name or jobs_dir mismatch would produce an empty result set an hour
    # from now rather than an error now.
    config = json.loads((work / trial_meta.JOB_CONFIG_NAME).read_text(encoding="utf-8"))
    if config.get("job_name") != expected:
        raise ValueError(
            f"job.json job_name {config.get('job_name')!r} does not match the "
            f"name the results are published under ({expected!r})"
        )
    if config.get("jobs_dir") != HARBOR_OUTPUT_DIR:
        raise ValueError(
            f"job.json jobs_dir must be {HARBOR_OUTPUT_DIR!r}, "
            f"got {config.get('jobs_dir')!r}"
        )
    for task in meta["tasks"]:
        if not (work / task).is_dir():
            raise FileNotFoundError(f"task {task} is absent from the bundle")
    _log(f"unpacked bundle for {expected}: {len(meta['tasks'])} task(s)")
    return work


def _harbor_env(meta: dict[str, Any]) -> dict[str, str]:
    """The environment harbor runs under: proxy credentials, minus Modal's leaks.

    Two things leak from a Modal container into its children and both break
    harbor, so the environment is scrubbed before it inherits anything:

    * `PYTHONPATH` carries Modal's *injected* client at `/pkg`, whose version is
      whichever client deployed this app. It shadows the `modal` harbor pins, and
      a client older than 1.5.1 fails every trial with
      `_Sandbox.create() got an unexpected keyword argument 'tags'`. Dropping
      `/pkg` lets harbor import the version its own dependency range asked for.
    * `MODAL_IS_REMOTE=1` makes the modal client ignore the credentials it is
      handed and authenticate as this container's task instead. Harbor would
      still work, but as a different principal than the documented service
      account, while its own credential precheck passed on tokens that were
      being discarded. Unsetting it puts harbor in exactly the configuration it
      has on a GitHub runner today.

    The CLI agents speak their vendor's protocol rather than going through
    the model transport, so each gets its own base-URL/key pair, as the workflow used to set.
    """
    key = os.environ["OPENROUTER_API_KEY"]
    env = dict(os.environ)
    env.pop("MODAL_IS_REMOTE", None)
    injected = [
        path
        for path in env.get("PYTHONPATH", "").split(os.pathsep)
        if path and not path.startswith("/pkg")
    ]
    env["PYTHONPATH"] = os.pathsep.join(injected)
    env.update(
        {
            "ANTHROPIC_BASE_URL": "https://openrouter.ai/api",
            "ANTHROPIC_API_KEY": key,
            "OPENAI_BASE_URL": "https://openrouter.ai/api/v1",
            "OPENAI_API_KEY": key,
            "OPENROUTER_API_KEY": key,
        }
    )
    # Per-agent `env` is deliberately not exported here. It travels in
    # job.json's agent config, which is how the workflow passed it before, and
    # harbor applies it per agent. Two agents in the default matrix set
    # different CLAUDE_CODE_MAX_OUTPUT_TOKENS values, so a shared process env
    # would have to pick one of them and would silently give the other the
    # wrong cap.
    for name in RUNNER_ONLY_ENV:
        env.pop(name, None)
    if model_routes.relay_enabled():
        # Grok Build gets a relay token in its agent env, and Terminus-2 its
        # xAI key in llm_kwargs, which LiteLLM sends on every call. Harbor
        # itself needs no xAI key, so a task cannot template one.
        env.pop("XAI_API_KEY", None)
    elif any(a.get("agent", a.get("name")) == "grok-build" for a in meta.get("agents", [])):
        env["XAI_API_KEY"] = os.environ["XAI_API_KEY"]
    return env


def _refuse_credential_templates(work: Path, tasks: list[str]) -> None:
    """Before any sandbox starts: no task.toml env table may name a runner credential."""
    environment_kwargs.refuse_env_templates(
        [work / t for t in tasks], PROTECTED_TASK_ENV, PROTECTED_TASK_ENV_PREFIXES)


def _job_config_tasks(work: Path) -> list[str]:
    """The task paths Harbor will run from job.json, relative to `work`, its cwd.

    Harbor fetches dataset, git and registry tasks itself, so the runner could
    not check their task.toml first. The workflow never stages them; refuse.
    """
    config = json.loads((work / trial_meta.JOB_CONFIG_NAME).read_text())
    if config.get("datasets"):
        raise environment_kwargs.TaskEnvError(
            f"{trial_meta.JOB_CONFIG_NAME} names datasets; the runner only runs local task paths")
    paths = []
    for entry in config.get("tasks") or []:
        if (not isinstance(entry, dict) or not isinstance(entry.get("path"), str)
                or entry.get("git_url") is not None or entry.get("name") is not None):
            raise environment_kwargs.TaskEnvError(
                f"{trial_meta.JOB_CONFIG_NAME} lists a task that is not a local path")
        paths.append(entry["path"])
    return paths


def _stream(command: list[str], *, cwd: Path, env: dict[str, str], log: Path,
            timeout_sec: float | None = None, cleanup_sec: float = 60) -> int:
    """Run a command, echoing output to both Modal's logs and a saved file.

    Streamed rather than captured because the interesting case is a run that has
    been going for nine hours and someone wants to know what it is doing.
    """
    _log(f"$ {' '.join(command)}")
    with log.open("w", encoding="utf-8") as handle:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            # Nothing here can answer a prompt, so close stdin rather than
            # inherit it. -y already suppresses the prompts harbor has today;
            # this bounds what a future one can cost, which is a job that dies
            # at once instead of one that blocks for the full sandbox timeout.
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            start_new_session=timeout_sec is not None,
        )
        expired = threading.Event()
        stopped = threading.Event()

        def send(sig: int) -> None:
            try:
                os.killpg(process.pid, sig)
            except ProcessLookupError:
                pass

        def expire() -> None:
            expired.set()
            _log(f"command exceeded {timeout_sec:g}s; interrupting for cleanup")
            send(signal.SIGINT)
            if not stopped.wait(cleanup_sec):
                _log("cleanup grace expired; killing the command process group")
                send(signal.SIGKILL)

        timer = threading.Timer(timeout_sec, expire) if timeout_sec is not None else None
        if timer is not None:
            timer.start()
        try:
            assert process.stdout is not None
            for line in process.stdout:
                handle.write(line)
                print(line.rstrip("\n"), flush=True)
            code = process.wait()
        finally:
            stopped.set()
            if timer is not None:
                timer.cancel()
                timer.join()
                if expired.is_set():
                    # A child may close stdout and outlive a parent that handled
                    # SIGINT. Do not leave that child running after cleanup.
                    send(signal.SIGKILL)
            if process.stdout is not None:
                process.stdout.close()
        if expired.is_set():
            code = 124
    _log(f"exit {code}: {' '.join(command[:2])}")
    return code


def _environment_flags(work: Path, tasks: list[str], environment_type: str = "daytona") -> list[str]:
    """`--ek` flags for the sandbox lifetime cap and task runtime options.

    Harbor ignores `[environment.kwargs]` in a task.toml -- it validates, then
    drops the table -- so the runner reads it and passes it as a job-level
    kwarg, which does reach the sandbox and, through Harbor copying the job's
    environment config, the separate verifier as well. See environment_kwargs.
    """
    settings = environment_kwargs.for_tasks([work / t for t in tasks])
    # Twelve hours of agent execution plus setup and artifact collection buffer.
    extra = environment_kwargs.flags(settings)
    if environment_type == "daytona":
        extra += ["--ek", "ttl_minutes=780"]
    elif environment_type == "modal":
        extra += ["--ek", "sandbox_timeout_secs=46800"]
    if extra:
        _log(f"harbor environment options: {' '.join(extra)}")
    return extra


def _on_provider(config: dict[str, Any], provider: str) -> dict[str, Any]:
    """*config* with its sandboxes on *provider*: the environment type and the
    sandbox lifetime option change, every other option stays."""
    environment = config.get("environment", {})
    options = {key: value for key, value in environment.get("kwargs", {}).items()
               if key not in ("ttl_minutes", "sandbox_timeout_secs")}
    options.update({"sandbox_timeout_secs": 46800} if provider == "modal" else {"ttl_minutes": 780})
    return {**config, "environment": {**environment, "type": provider, "kwargs": options}}


def _harbor_command(work: Path, meta: dict[str, Any], config: Path, environment_type: str) -> list[str]:
    # Trials, anti-cheat and no-op all come through here, so one place carries
    # the task's runtime choice to all three.
    return ["harbor", "run", "-y", "-c", str(config),
            *_environment_flags(work, meta["tasks"], environment_type),
            *environment_kwargs.run_label_flags(meta),
            *trial_retry.flags()]


def _harbor_run(work: Path, meta: dict[str, Any], *, started: float | None = None) -> int:
    # Checked first: `harbor run -y` (below) accepts every passthrough a task
    # declares, so this is what keeps one off the runner's credentials.
    _refuse_credential_templates(work, [*meta["tasks"], *_job_config_tasks(work)])
    # -y matters here and is easy to lose. A task that declares
    # [environment.env] or [verifier.env] passthrough makes harbor print the
    # variable table and ask "Proceed? (Y/n)". There is no terminal in this
    # container, so the prompt hits EOF and harbor aborts with exit 1 before
    # running anything. Every workflow invocation passed -y before the run moved
    # here; swapping the CLI flags for a JobConfig dropped it, and no fixture
    # declares passthrough so nothing noticed until a reference task did.
    path = work / trial_meta.JOB_CONFIG_NAME
    config = trial_retry.with_backoff(json.loads(path.read_text()))
    path.write_text(json.dumps(config))
    staged = config.get("environment", {}).get("type", "docker")
    environment_type = staged
    override = bool(meta.get("sandbox_provider")) or task_policy.unrestricted_tasks(meta["tasks"])
    if override:
        environment_type = task_policy.environment(meta["tasks"], meta.get("sandbox_provider", ""))
    # A GPU no-op tries Daytona spot first and falls back to Modal on demand,
    # whatever provider the job saved. Without Daytona credentials it cannot
    # ask for spot, so it runs on Modal at once.
    gpu = _noop_spot_gpu(work, meta, environment_type)
    daytona = None
    if gpu is not None:
        daytona = _daytona_client()
        if daytona is None:
            _log("no Daytona credentials; the GPU no-op runs on Modal")
            gpu = None
        environment_type = "daytona" if daytona is not None else "modal"
    elif environment_type in provider_fallback.PROVIDERS:
        # A GPU no-op has its own fallback from Daytona spot to Modal (above).
        environment_type = _preflight(meta, _task_options(work, meta["tasks"]), environment_type)
    if override or environment_type != staged:
        path.write_text(json.dumps(_on_provider(config, environment_type)))
    if gpu is not None:
        # A job config of its own, so Harbor records the provider the on-demand
        # attempt ran on. `--env` would change the type but keep Daytona's
        # ttl_minutes from the config.
        (work / NOOP_MODAL_CONFIG_NAME).write_text(json.dumps(_on_provider(config, "modal")))
    # Relay tokens last no longer than this function can run, and are revoked
    # when the run ends.
    routing = dict(
        run_id=meta["run_id"],
        expires_at=int(time.time()) + trial_meta.FUNCTION_TIMEOUT_SEC,
        on_mint=lambda token: _remember_token(work, meta, token),
    )
    if gpu is None:
        with model_routes.runtime_job(path, **routing) as runtime:
            command = _harbor_command(work, meta, runtime, environment_type)
            if meta["kind"] == trial_meta.NOOP:
                _note_noop_provider(work, environment_type)
            code = _stream(
                command,
                cwd=work,
                env=_harbor_env(meta),
                log=work / "harbor-run.log",
            )
        # The no-op verdict reads one job, so a no-op gets no follow-up.
        if meta["kind"] == trial_meta.NOOP or environment_type not in provider_fallback.PROVIDERS:
            return code
        return _sandbox_followup(work, meta, config, environment_type, routing, code, started)
    with model_routes.runtime_job(path, **routing) as runtime:
        command = _harbor_command(work, meta, runtime, environment_type)
        with model_routes.runtime_job(work / NOOP_MODAL_CONFIG_NAME, **routing) as fallback:
            if started is None:
                started = _job_started if _job_started is not None else _now()
            return _noop_on_spot(work, meta, spot=command,
                                 on_demand=_harbor_command(work, meta, fallback, "modal"),
                                 gpu=gpu, started=started, daytona=daytona)


def _task_options(work: Path, tasks: list[str]) -> dict[str, Any]:
    """The tasks' environment options, as Harbor gets them (environment_kwargs);
    empty when they cannot be read, which fails the job later on its own."""
    try:
        return environment_kwargs.for_tasks([work / task for task in tasks])
    except Exception:
        return {}


def _preflight(meta: dict[str, Any], options: dict[str, Any], environment_type: str) -> str:
    """The provider the job runs on: *environment_type*, or the other one when
    its preflight shows it is down (provider_fallback). A move is never silent:
    it sends a `degraded` alert naming the provider. Never fails the job: a
    preflight that cannot run leaves the job where it was."""
    try:
        chosen = provider_fallback.choose_provider(
            environment_type, meta["tasks"], meta, now=_now(), probe=_probe_sandbox, options=options)
    except Exception as exc:
        _log(f"preflight skipped ({type(exc).__name__}); the job runs on {environment_type}")
        return environment_type
    if chosen != environment_type:
        why = ("fault injection marks it down for this PR"
               if environment_type in provider_fallback.injected_down(meta) else "its preflight sandbox failed")
        _log(f"preflight: {environment_type} is down ({why}); the job runs on {chosen}")
        _page_outage(environment_type, meta, f"io1: {environment_type} preflight failed; job moved to {chosen}",
                     f"{environment_type} is down ({why}), so the job runs on {chosen}.",
                     stage="preflight", impact="degraded")
    return chosen


def _probe_sandbox(provider: str) -> None:
    """Create and delete a tiny sandbox on *provider*. Raises when it cannot."""
    if provider == "daytona":
        client = _daytona_client()
        if client is None:
            raise RuntimeError("no Daytona credentials")
        provider_fallback.probe_daytona(client)
    else:
        provider_fallback.probe_modal()


def _followup_need_sec(work: Path, tasks: list[str]) -> float | None:
    """How long a follow-up job needs: the largest agent timeout among *tasks*
    plus its verifier's and image build's, FOLLOWUP_MARGIN_SEC for setup and collection, and
    FOLLOWUP_ANALYSIS_SEC for the judge and timelines after it. None when a
    task sets no agent timeout, since the follow-up could then run unbounded."""
    need = 0.0
    for task in tasks:
        try:
            config = tomllib.loads((work / task / "task.toml").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        agent = (config.get("agent") or {}).get("timeout_sec")
        if isinstance(agent, bool) or not isinstance(agent, (int, float)) or agent <= 0:
            return None
        verifier = (config.get("verifier") or {}).get("timeout_sec", HARBOR_VERIFIER_TIMEOUT_SEC)
        verifier = verifier if isinstance(verifier, (int, float)) and not isinstance(verifier, bool) else 0
        # The other provider has never built this task's image, so its build counts too.
        build = (config.get("environment") or {}).get("build_timeout_sec", 0)
        build = build if isinstance(build, (int, float)) and not isinstance(build, bool) else 0
        need = max(need, agent + verifier + build)
    return need + FOLLOWUP_MARGIN_SEC + FOLLOWUP_ANALYSIS_SEC


def _capacity_wait_sec(runtime: Path) -> float:
    """The longest capacity preflight wait (`capacity_preflight_timeout_sec`)
    among the agents of the runtime job config *runtime*, or 0."""
    agents = json.loads(runtime.read_text(encoding="utf-8")).get("agents") or []
    waits = [(agent.get("kwargs") or {}).get("capacity_preflight_timeout_sec", 0)
             for agent in agents if isinstance(agent, dict)]
    return max([w for w in waits if isinstance(w, (int, float)) and not isinstance(w, bool)] or [0])


def _sandbox_followup(work: Path, meta: dict[str, Any], config: dict[str, Any], provider: str,
                      routing: dict[str, Any], code: int, started: float | None) -> int:
    """Run the job's sandbox-failed trials once more on the other provider.

    One follow-up Harbor job per task with failures
    (provider_fallback.fallback_configs), each holding only the trials that
    ended in a sandbox error after Harbor's retries, with its own relay tokens.
    It runs only when the other provider passes its preflight and a whole
    trial still fits in what is left of this function. Then the trials the
    follow-ups replaced, and follow-up trials that replaced nothing, move out
    of the Harbor output (_settle_fallback). Always returns the primary job's
    exit code: the follow-up's own failures show in its trials, and any
    trial it did not replace still pages.
    """
    try:
        primary = _trial_rows(work / HARBOR_OUTPUT_DIR / trial_meta.job_name(meta))
        target = provider_fallback.other(provider)
        options = _task_options(work, meta["tasks"])
        followups = provider_fallback.fallback_configs(
            config, provider_fallback.sandbox_failures(primary), target, options=options)
        if not followups:
            return code
        if started is None:
            started = _job_started if _job_started is not None else _now()
        state = provider_fallback.provider_state(target, meta, now=_now(), probe=_probe_sandbox)
        if state != provider_fallback.OK:
            _log(f"sandbox fallback skipped: {target} did not pass its preflight ({state}); "
                 "the failed trials stand")
            return code
        for followup in followups:
            tasks = [entry["path"] for entry in followup["tasks"]]
            left = started + trial_meta.FUNCTION_TIMEOUT_SEC - spot_gpus.FINISH_RESERVE_SEC - _now()
            need = _followup_need_sec(work, tasks)
            if need is None or left < need:
                _log(f"sandbox fallback for {', '.join(tasks)} skipped: it needs "
                     f"{'an agent timeout' if need is None else f'{need / 60:.0f} minute(s)'}, "
                     f"and {left / 60:.0f} minute(s) are left in this function; the failed trials stand")
                continue
            suffix = followup["job_name"].removeprefix(config["job_name"])
            path = work / f"job{suffix}.json"
            path.write_text(json.dumps(_on_provider(followup, target)))
            trials = followup["n_attempts"] * len(followup["agents"])
            _log(f"sandbox fallback: {trials} trial(s) of {', '.join(tasks)} failed on {provider}; "
                 f"running them on {target} as {followup['job_name']}")
            with model_routes.runtime_job(path, **routing) as runtime:
                # A Grok trial may first wait out its capacity preflight (#365).
                wait = _capacity_wait_sec(Path(runtime))
                if left < need + wait:
                    _log(f"sandbox fallback for {', '.join(tasks)} skipped: it needs "
                         f"{(need + wait) / 60:.0f} minute(s) with its capacity wait, and "
                         f"{left / 60:.0f} minute(s) are left in this function; the failed trials stand")
                    continue
                followup_code = _stream(
                    _harbor_command(work, meta, runtime, target),
                    cwd=work,
                    env=_harbor_env(meta),
                    log=work / f"harbor-run{suffix}.log",
                    # Stop in time to leave the judge and timelines their budgeted share.
                    timeout_sec=left - FOLLOWUP_ANALYSIS_SEC,
                )
            if followup_code != 0:
                _log(f"sandbox fallback {followup['job_name']} exited {followup_code}")
    except Exception as exc:
        # The primary job's trials stand; a follow-up that broke never fails the job.
        _log(f"sandbox fallback failed ({type(exc).__name__}); the failed trials stand")
    finally:
        _settle_fallback(work, meta)
    return code


def _job_dirs(work: Path, meta: dict[str, Any]) -> tuple[Path, list[Path]]:
    """The job's Harbor job directory, and its follow-up jobs' directories."""
    name = trial_meta.job_name(meta)
    root = work / HARBOR_OUTPUT_DIR
    fallbacks = sorted((path for path in root.glob(f"{name}{provider_fallback.FALLBACK_SUFFIX}*")
                        if path.is_dir() and provider_fallback.is_fallback_job(name, path.name)),
                       key=lambda path: (len(path.name), path.name))
    return root / name, fallbacks


def _settle_fallback(work: Path, meta: dict[str, Any]) -> None:
    """Move every trial the merge leaves out of the Harbor output: the
    sandbox-failed trials the follow-ups replaced, and follow-up trials that
    replaced nothing. They go under REPLACED_TRIALS_DIR/<job>/, which is
    published beside the output, so the output holds exactly the trials the
    results name and the trajectory gate sees no orphans. Never fails the job."""
    primary, fallbacks = _job_dirs(work, meta)
    if not fallbacks:
        return
    try:
        rows = [(primary, row) for row in _trial_rows(primary)]
        followup = [(job, row) for job in fallbacks for row in _trial_rows(job)]
        merged = {id(row) for row in provider_fallback.merge_rows(
            [row for _, row in rows], [row for _, row in followup])}
        moved = 0
        for job, row in rows + followup:
            if id(row) in merged:
                continue
            destination = work / REPLACED_TRIALS_DIR / job.name / row["trial_name"]
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(job / row["trial_name"]), str(destination))
            moved += 1
        _log(f"sandbox fallback: moved {moved} replaced or unused trial(s) to {REPLACED_TRIALS_DIR}")
    except Exception as exc:
        _log(f"sandbox fallback: could not settle the follow-up trials ({type(exc).__name__})")


def _noop_spot_gpu(work: Path, meta: dict[str, Any], environment_type: str) -> str | None:
    """The GPU type a no-op's Daytona spot attempts wait for, or None to run it
    on the job's own provider as before.

    Spot is GPU-only, so every task the job runs must request one. The saved
    provider does not matter: a no-op saved with `modal` still tries Daytona
    spot first. A task that runs only on Modal (task_policy) never does.
    """
    if (meta["kind"] != trial_meta.NOOP or environment_type not in ("daytona", "modal")
            or task_policy.unrestricted_tasks(meta["tasks"])):
        return None
    kinds = [spot_gpus.gpu_type(work / task)
             for task in dict.fromkeys([*meta["tasks"], *_job_config_tasks(work)])]
    return kinds[0] if kinds and None not in kinds else None


def _note_noop_provider(work: Path, provider: str) -> None:
    """Note the provider the no-op attempt about to start runs on.

    Each attempt overwrites it. A dropped attempt is always followed by another,
    so what the verdict reads is the kept attempt's provider. The saved
    `sandbox_provider` in meta.json stays the one chosen at submission.
    """
    path = work / NOOP_PROVIDER_NAME
    path.unlink(missing_ok=True)
    if provider in ("daytona", "modal"):
        path.write_text(provider, encoding="utf-8")


def _noop_provider(work: Path) -> str | None:
    """The provider _note_noop_provider noted, or None."""
    path = work / NOOP_PROVIDER_NAME
    if path.is_symlink() or not path.is_file():
        return None
    provider = path.read_text(encoding="utf-8").strip()
    return provider if provider in ("daytona", "modal") else None


def _daytona_client() -> spot_gpus.Daytona | None:
    """The Daytona reads spot needs, or None without DAYTONA_API_KEY."""
    try:
        return spot_gpus.Daytona.from_env(os.environ)
    except ValueError:
        return None


def _noop_on_spot(work: Path, meta: dict[str, Any], *, spot: list[str], on_demand: list[str],
                  gpu: str, started: float, daytona: spot_gpus.Daytona) -> int:
    """Run the no-op on a Daytona spot GPU, falling back to Modal (spot_gpus).

    *spot* is the Harbor command on Daytona; each spot attempt adds the spot
    kwarg to it. *on_demand* is the command on Modal, from its own job config,
    with Modal's sandbox lifetime and no spot kwarg. Each Harbor run's deadline
    is the time left in this function, less the reserve the verdict, cleanup,
    publication and callback need. A dropped attempt's job directory and log go
    before the next attempt starts, so only the kept attempt is judged and
    published.
    """
    log_path = work / "harbor-run.log"
    job = work / HARBOR_OUTPUT_DIR / trial_meta.job_name(meta)
    env = _harbor_env(meta)

    def run(on_spot: bool, timeout_sec: float) -> int:
        command = [*spot, *spot_gpus.SPOT_FLAGS] if on_spot else on_demand
        _log(f"no-op attempt on {'Daytona spot' if on_spot else 'Modal on demand'}")
        # The provider only: Fellows may see it, never the GPU kind.
        _note_noop_provider(work, "daytona" if on_spot else "modal")
        return _stream(command, cwd=work, env=env, log=log_path, timeout_sec=timeout_sec)

    def reset() -> None:
        shutil.rmtree(job, ignore_errors=True)
        log_path.unlink(missing_ok=True)

    try:
        return spot_gpus.run_attempts(
            run=run, reset=reset, jobs_dir=work / HARBOR_OUTPUT_DIR, gpu=gpu,
            run_id=str(meta["run_id"]), daytona=daytona, log=_log,
            budget_end=started + trial_meta.FUNCTION_TIMEOUT_SEC - spot_gpus.FINISH_RESERVE_SEC,
        )
    finally:
        # Before the verdict reads the trial and anything is published.
        spot_gpus.hide_spot(work / HARBOR_OUTPUT_DIR, logs=[log_path])


def _judge(work: Path, meta: dict[str, Any], trials: Path, job_name: str, log: str) -> Path:
    """Run harbor analyze over a directory of trials; returns where its report goes."""
    code = _stream(
        [
            "harbor", "analyze",
            *model_routes.judge_args(),
            *environment_kwargs.run_label_flags(meta),
            "-e", "modal",
            "--n-concurrent", ANALYZE_CONCURRENCY,
            "-r", ANALYZE_RUBRIC,
            "--job-name", job_name,
            "-o", "analyze-jobs",
            str(trials),
        ],
        cwd=work,
        env=_harbor_env(meta),
        log=work / log,
    )
    if code != 0:
        _log(f"harbor analyze exited {code} for {job_name}")
    return work / "analyze-jobs" / job_name / "analysis.json"


def _harbor_analyze(work: Path, meta: dict[str, Any]) -> None:
    """Analyze the completed trials. Never fatal: the rewards still stand.

    Each follow-up job's trials (provider_fallback) are judged in a report of
    their own. The trials they replaced left the output in _settle_fallback.
    """
    primary, fallbacks = _job_dirs(work, meta)
    _analyze_job(work, meta, primary.name, "")
    for job in fallbacks:
        _analyze_job(work, meta, job.name, job.name.removeprefix(primary.name))


def _analyze_job(work: Path, meta: dict[str, Any], name: str, tag: str) -> None:
    """Judge the trials of the Harbor job *name*; *tag* keeps its logs and
    retry directories apart from another job's."""
    job_dir = work / HARBOR_OUTPUT_DIR / name
    results = work / trial_meta.ANALYZE_RESULTS_DIR
    results.mkdir(parents=True, exist_ok=True)
    if not any(job_dir.rglob("result.json")):
        _log(f"no trial results to analyze in {name}")
        return
    report = _judge(work, meta, job_dir, name, f"harbor-analyze{tag}.log")
    if not report.exists():
        _log(f"no analysis report for {name}; publishing rewards without it")
        return
    document = json.loads(report.read_text(encoding="utf-8"))
    for attempt in range(1, ANALYZE_RETRIES + 1):
        failed = [entry["trial_name"] for entry in document.get("results") or []
                  if isinstance(entry, dict) and entry.get("error") and entry.get("trial_name")
                  and (job_dir / entry["trial_name"]).is_dir()]
        if not failed:
            break
        _log(f"the judge failed on {len(failed)} trial(s); judging them again "
             f"({attempt}/{ANALYZE_RETRIES}): {', '.join(failed)}")
        retry = work / f"analyze-retry{tag}-{attempt}"
        retry.mkdir()
        (retry / "job.log").write_text(f"Trials of {name} the judge failed on.\n")
        for trial in failed:
            shutil.copytree(job_dir / trial, retry / trial,
                            ignore=shutil.ignore_patterns("analysis.json", "analysis.md"))
        again = _judge(work, meta, retry, f"{name}-retry{attempt}",
                       f"harbor-analyze{tag}-retry{attempt}.log")
        if not again.exists():
            continue
        redone = {entry["trial_name"]: entry
                  for entry in json.loads(again.read_text(encoding="utf-8")).get("results") or []
                  if isinstance(entry, dict) and entry.get("trial_name") in failed}
        document["results"] = [redone.get(entry.get("trial_name"), entry)
                               if isinstance(entry, dict) else entry
                               for entry in document["results"]]
    (results / f"{name}.json").write_text(json.dumps(document, indent=2), encoding="utf-8")


def _timeline_kind(meta: dict[str, Any]) -> str:
    """The timeline contract's kind: a calibration rollout, a light run or a /run."""
    if meta.get("trial_stage") == "calibration":
        return "calibration"
    if meta.get("trial_mode") == "light":
        return "light"
    return "run"


def _time_left() -> float:
    """Seconds this function can still spend before its reserve for publishing."""
    started = _job_started if _job_started is not None else _now()
    return started + _job_timeout_sec - TIMELINE_RESERVE_SEC - _now()


def _timeline_harbor(work: Path, meta: dict[str, Any], dataset: Path, job_name: str,
                     log: str) -> Path | None:
    """The timeline scoring session: a Harbor job over the scoring wrapper
    tasks in *dataset*, with the timeline agent and model, harbor analyze's
    sandbox provider and labels, at TIMELINE_EFFORT."""
    left = _time_left()
    if left < TIMELINE_MIN_PASS_SEC:
        _log(f"timeline scoring {job_name} skipped: {left / 60:.0f} minute(s) left in this function")
        return None
    code = _stream(
        [
            "harbor", "run", "-y",
            "-p", str(dataset),
            *model_routes.timeline_args(reasoning_effort=TIMELINE_EFFORT),
            *environment_kwargs.run_label_flags(meta),
            "-e", "modal",
            "--n-concurrent", TIMELINE_CONCURRENCY,
            "--job-name", job_name,
            "-o", TIMELINE_JOBS_DIR,
        ],
        cwd=work,
        env=_harbor_env(meta),
        log=work / log,
        timeout_sec=left,
    )
    if code != 0:
        _log(f"harbor run exited {code} for {job_name}")
    return work / TIMELINE_JOBS_DIR / job_name


def _scoring_cache() -> Path:
    return Path(JOBS_MOUNT) / TIMELINE_SCORING_DIR


def _commit_scoring_cache() -> None:
    """Persist a newly cached scoring document. Never fatal."""
    try:
        volume.commit()
    except Exception as exc:
        _log(f"timeline scoring cache not committed ({type(exc).__name__})")


def _build_timelines(work: Path, meta: dict[str, Any], trials: Path) -> Path | None:
    """Write `work/timelines/{job_name}.json`, with a CSV and a verification
    file per trial under `work/timelines/{job_name}/`, for the trials under *trials*.

    The task directories are read from *work*, where the job's bundle put them.
    """
    try:
        model_names = model_routes.result_model_names(meta["agents"])
    except Exception as exc:
        # A roster entry since removed from the registry: keep Harbor's names.
        _log(f"timeline: model names unresolved ({type(exc).__name__}); using Harbor's")
        model_names = {}
    # None without the keys: the build then says so in its log and in each trial's doubts.
    models = timeline_models.from_env(Path(JOBS_MOUNT) / timeline_models.CACHE_DIR)
    built = timeline_pipeline.build(
        job_dir=trials,
        task_root=work,
        out_dir=work / trial_meta.TIMELINES_DIR,
        scratch=work / "timeline-tasks",
        run_id=str(meta["run_id"]),
        kind=_timeline_kind(meta),
        job_name=trial_meta.job_name(meta),
        head_sha=meta.get("head_sha"),
        model_names=model_names,
        run_harbor=lambda dataset, job_name, log: _timeline_harbor(work, meta, dataset, job_name, log),
        log=_log,
        scoring_cache=_scoring_cache(),
        read_own=True,
        models=models,
        # The scoring session runs first and may take most of what is left.
        own_deadline=lambda: _time_left() >= TIMELINE_OWN_MIN_SEC,
    )
    _commit_scoring_cache()
    return built


def _trial_timelines(work: Path, meta: dict[str, Any]) -> None:
    """Build the job's trial timelines. Never fatal: the job publishes without them.

    Runs only where the judge may read the trials (after a completed backstop
    pass), and only for `/run` jobs: trials, light runs and calibration rollouts.
    The scoring session reads only the task's files and a few reward.json
    objects; every trial is read by code.
    """
    if meta["kind"] != trial_meta.RUN:
        return
    # The scoring wrappers carry their own kind; the job's cleanup deletes that kind too.
    labeled = {**meta, "sandbox_kind": TIMELINE_SANDBOX_KIND}
    try:
        _build_timelines(work, labeled, work / HARBOR_OUTPUT_DIR / trial_meta.job_name(meta))
    except Exception as exc:
        _log(f"timelines skipped ({type(exc).__name__}): {_scrub_detail(str(exc))[:500]}")
        shutil.rmtree(work / trial_meta.TIMELINES_DIR, ignore_errors=True)


# --------------------------------------------------------------------------- #
# Results
# --------------------------------------------------------------------------- #


def _iso_to_epoch(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).timestamp()
    except ValueError:
        return None


def _safe(value: str) -> str:
    return value.replace("/", "-")


def _trial_rows(job_dir: Path) -> list[dict[str, Any]]:
    """Flatten harbor's per-trial `result.json` files into result rows."""
    rows: list[dict[str, Any]] = []
    if not job_dir.exists():
        return rows
    for trial_dir in sorted(job_dir.iterdir()):
        if not trial_dir.is_dir() or "__" not in trial_dir.name:
            continue
        result = trial_dir / "result.json"
        if not result.exists():
            continue
        try:
            data = json.loads(result.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        config = data.get("config") or {}
        agent_config = config.get("agent") or {}
        task_config = config.get("task") or {}
        environment = (config.get("environment") or {}).get("type")
        rewards = (data.get("verifier_result") or {}).get("rewards") or {}
        execution = data.get("agent_execution") or {}
        started = _iso_to_epoch(execution.get("started_at"))
        finished = _iso_to_epoch(execution.get("finished_at"))
        rows.append(
            {
                "task": task_config.get("path") or data.get("task_name") or "",
                "agent": agent_config.get("name") or "",
                "model": agent_config.get("model_name") or "",
                "reward": rewards.get("reward"),
                "invalid": rewards.get("invalid"),
                "rewards": rewards,
                "cost_usd": (data.get("agent_result") or {}).get("cost_usd"),
                "duration_secs": (
                    int(finished - started) if (started and finished) else None
                ),
                "error": (data.get("exception_info") or {}).get("exception_type"),
                # The sandbox provider the trial ran on: the job's, or the
                # other one for a follow-up job's trial (provider_fallback).
                "environment": environment if isinstance(environment, str) else None,
                # Driver and SM clocks of the sandboxes this trial ran on
                # (AF-30), from the record Harbor writes beside result.json.
                "gpu_environment": gpu_environment.summarize_trial(trial_dir),
                # Harbor's name for the trial: its directory under the job, and
                # what its analysis verdict is keyed by. It is the only thing
                # that ties a result to the trajectory it came from.
                "trial_name": trial_dir.name,
                "_sort": data.get("started_at") or trial_dir.name,
            }
        )
    return rows


def _job_rows(work: Path, meta: dict[str, Any]) -> list[dict[str, Any]]:
    """The job's result rows: its own trials and its follow-up jobs'. After
    _settle_fallback the replaced trials are no longer in either."""
    primary, fallbacks = _job_dirs(work, meta)
    return [row for job in (primary, *fallbacks) for row in _trial_rows(job)]


def _calibrate(work: Path, meta: dict[str, Any]) -> int:
    """Run every planned baseline repetition. Returns a shell-style exit code.

    This replaces a three-cell GitHub job matrix. Those cells each had their own
    filesystem and so could all use the same fixed directory names; here they
    share one container, so every repetition gets its own subtree. Getting that
    wrong would have three runs overwriting one another's captured submission
    and the aggregate quietly averaging the same run three times.

    Repetitions run concurrently and independently: as with the matrix's
    `fail-fast: false`, one failing must not cost the others, because the
    aggregation reports which repetitions are missing.
    """
    # The oracle runs against tasks built from this task.toml, env tables included.
    _refuse_credential_templates(work, [meta["task_path"]])
    if meta["kind"] == trial_meta.REFERENCE:
        from reference_solution import select_reference
        select_reference(work / meta["task_path"])
    runs = meta["calibration_runs"]
    # Resolved once, before any repetition starts: a malformed option should
    # fail the job here, not once per concurrent run.
    provider = task_policy.environment([meta["task_path"]], meta.get("sandbox_provider", ""))
    extra = _environment_flags(work, [meta["task_path"]], provider)
    extra += environment_kwargs.run_label_flags(meta)
    extra += trial_retry.flags()
    _log(f"calibrating {len(runs)} repetition(s) concurrently")
    workers = len(runs) if task_policy.unrestricted(meta["task_path"]) else min(3, len(runs))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        outcomes = list(pool.map(
            lambda entry: _calibrate_once(work, meta, entry, extra), runs))
    failed = [entry["run"] for entry, ok in zip(runs, outcomes) if not ok]
    if failed:
        _log(f"repetition(s) {failed} did not produce the requested results")
        return 1
    return 0


def _calibrate_once(
    work: Path, meta: dict[str, Any], entry: dict[str, Any], extra: list[str] = (),
) -> bool:
    """One repetition: baseline capturing its submission, then the test replay.

    The replay is the point of the two phases. The verifier scores the files the
    baseline actually produced rather than re-running it, so validation and test
    describe the same attempt.
    """
    number, seed = entry["run"], entry["seed"]
    task = meta["task_path"]
    provider = task_policy.environment([task], meta.get("sandbox_provider", ""))
    job = trial_meta.job_name(meta)
    cell = work / f"calibration-{number}"
    cell.mkdir(parents=True, exist_ok=True)
    results = cell / "calibration-result"
    results.mkdir(parents=True, exist_ok=True)
    env = _harbor_env(meta)
    prefix = f"run {number} (seed {seed})"

    def step(name: str, command: list[str]) -> bool:
        if command[0] == "harbor" and not task_policy.unrestricted(task):
            command = ["python3", "tools/trial-runner/baseline_run.py", *command[1:]]
        code = _stream(command, cwd=work, env=env, log=cell / f"{name}.log")
        if code != 0:
            _log(f"{prefix}: {name} exited {code}")
        return code == 0

    def harbor_step(name: str, task_dir: str, command: list[str]) -> bool:
        # Harbor runs the task.toml that calibrate.py rewrote line by line, not
        # the source one checked in _calibrate, so check what it will run.
        _refuse_credential_templates(cell, [task_dir])
        return step(name, command)

    agent_env = ["--agent-env", f"SEED={seed}", "--agent-env", f"RSI_BASELINE_RUN={number}"]

    environment = entry.get("environment", "both")
    if environment == "verifier":
        if not step("prepare-test", [
            "python3", CALIBRATE_SCRIPT, "prepare", task,
            str(cell / "calibration-test-task"), "--split", "test", "--verifier-only",
        ]):
            return False
        if not harbor_step("harbor-test", "calibration-test-task", [
            "harbor", "run", "-p", str(cell / "calibration-test-task"),
            "--agent", "oracle", "--env", provider, "-y", *agent_env, *extra,
            "--artifact", "/workspace/submission", "-n", "1", "-o", str(cell / "harbor-test-output"),
            "--job-name", f"{job}-test-{number}",
        ]):
            return False
        return step("extract-test", [
            "python3", CALIBRATE_SCRIPT, "extract", task,
            str(cell / "harbor-test-output"), str(results / "test.json"),
            "--split", "test", "--run", str(number), "--seed", str(seed),
            "--head-sha", meta["head_sha"], "--sandbox-provider", provider,
        ])

    if entry.get("mode") == "probe":
        if not step("prepare-probe", [
            "python3", CALIBRATE_SCRIPT, "prepare", task,
            str(cell / "calibration-task"), "--split", "validation", "--capture-submission",
        ]):
            return False
        ran = harbor_step("harbor-probe", "calibration-task", [
            "harbor", "run", "-p", str(cell / "calibration-task"),
            "--agent", "oracle", "--env", provider, "-y", *agent_env, *extra,
            "--disable-verification", "--artifact", "/workspace/submission", "-n", "1",
            "-o", str(cell / "harbor-primary-output"), "--job-name", f"{job}-probe-{number}",
        ])
        # Harbor can exit zero even when a trial failed. Inspect the actual
        # Oracle result and capture manifest, without requiring any reward.
        return step("extract-probe", [
            "python3", "tools/baseline-calibration/probe.py", "extract",
            "--harbor-output", str(cell / "harbor-primary-output"),
            "--output", str(results / "probe.json"), "--run", str(number),
            "--harbor-exit", "0" if ran else "1",
        ])

    if not step("prepare-validation", [
        "python3", CALIBRATE_SCRIPT, "prepare", task,
        str(cell / "calibration-task"), "--split", "validation",
        "--capture-submission",
    ]):
        return False

    if not harbor_step("harbor-validation", "calibration-task", [
        "harbor", "run", "-p", str(cell / "calibration-task"),
        "--agent", "oracle", "--env", provider, "-y", *agent_env, *extra,
        "--artifact", "/workspace/submission", "-n", "1",
        "-o", str(cell / "harbor-primary-output"),
        "--job-name", f"{job}-validation-{number}",
    ]):
        return False

    if not step("extract-validation", [
        "python3", CALIBRATE_SCRIPT, "extract", task,
        str(cell / "harbor-primary-output"), str(results / "validation.json"),
        "--split", "validation", "--run", str(number), "--seed", str(seed),
        "--head-sha", meta["head_sha"], "--sandbox-provider", provider,
    ]):
        return False

    if environment == "starter":
        return True

    if not step("prepare-replay", [
        "python3", CALIBRATE_SCRIPT, "prepare-replay", task,
        str(cell / "harbor-primary-output"), str(cell / "calibration-test-task"),
        "--split", "test",
    ]):
        return False

    if not harbor_step("harbor-test", "calibration-test-task", [
        "harbor", "run", "-p", str(cell / "calibration-test-task"),
        "--agent", "oracle", "--env", provider, "-y", *agent_env, *extra,
        "-n", "1", "-o", str(cell / "harbor-test-output"),
        "--job-name", f"{job}-test-{number}",
    ]):
        return False

    if not step("extract-test", [
        "python3", CALIBRATE_SCRIPT, "extract", task,
        str(cell / "harbor-test-output"), str(results / "test.json"),
        "--split", "test", "--run", str(number), "--seed", str(seed),
        "--head-sha", meta["head_sha"], "--sandbox-provider", provider,
    ]):
        return False

    _log(f"{prefix}: paired validation and test results recorded")
    return True


def _noop_verdict(work: Path, meta: dict[str, Any], harbor_exit: int) -> None:
    """Judge the no-op run, using the trusted script from the bundle.

    Run whatever harbor did: the script turns a failed run into a verdict with a
    reason, so the collecting workflow always has something to publish a status
    from rather than having to infer one from an absent artifact.
    """
    out_dir = work / trial_meta.results_dir(meta)
    out_dir.mkdir(parents=True, exist_ok=True)
    # The provider the kept attempt ran on, as baseline results record theirs.
    provider = _noop_provider(work)
    code = _stream(
        [
            "python3", NOOP_VERDICT_SCRIPT,
            "--task-path", meta["task_path"],
            "--job-dir", f"{HARBOR_OUTPUT_DIR}/{trial_meta.job_name(meta)}",
            "--harbor-exit", str(harbor_exit),
            "--head-sha", meta["head_sha"],
            *(["--sandbox-provider", provider] if provider else []),
            "--output", str(out_dir / "result.json"),
        ],
        cwd=work,
        env=dict(os.environ),
        log=work / "noop-verdict.log",
    )
    if code != 0:
        raise RuntimeError(f"the no-op verdict script exited {code}")


def _synthesize_results(work: Path, meta: dict[str, Any], harbor_exit: int) -> None:
    """Write the result files the collecting workflow already reads.

    Every shape here is the one the workflows produced inline before the runs
    moved off the runner, field for field, so the result renderers and the
    no-op status step did not have to change.
    """
    if meta["kind"] == trial_meta.NOOP:
        _noop_verdict(work, meta, harbor_exit)
        return

    if meta["kind"] in trial_meta.CALIBRATION_KINDS:
        # One directory per repetition, named for the planned run, so the
        # aggregation can tell which of the expected repetitions is missing.
        out_dir = work / trial_meta.results_dir(meta)
        out_dir.mkdir(parents=True, exist_ok=True)
        for entry in meta["calibration_runs"]:
            produced = work / f"calibration-{entry['run']}" / "calibration-result"
            if produced.is_dir():
                shutil.copytree(produced, out_dir / str(entry["run"]), dirs_exist_ok=True)
        found = sorted(path.name for path in out_dir.iterdir() if path.is_dir())
        _log(f"published calibration results for repetition(s): {found or 'none'}")
        return

    out_dir = work / trial_meta.results_dir(meta)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = _job_rows(work, meta)
    names = model_routes.result_model_names(meta['agents'])
    for row in rows:
        identity = (row['agent'], row['model'])
        if identity not in names:
            raise ValueError(f'Unexpected result model identity: {identity}')
        row['model'] = names[identity]
        _log(f"{row['trial_name']}: {gpu_environment.describe(row['gpu_environment'])}")

    if meta["kind"] == trial_meta.CHEAT:
        # One cell per (task, agent, model): a cheat run has no trial index.
        # Otherwise the same evidence as a trial result, because the same matrix
        # gate reads it: rewards as numbers, the verifier's rewards payload, and
        # the error. Pre-formatted strings, and no payload, failed that gate on
        # every anti-cheat run, so a requested anti-cheat could never pass.
        for row in rows:
            payload = {
                "task": row["task"],
                "agent": row["agent"],
                "model": row["model"],
                "trial": "cheat",
                "trial_name": row["trial_name"],
                "reward": row["reward"],
                "invalid": row["invalid"],
                "rewards": row["rewards"],
                "cost_usd": row["cost_usd"],
                "duration_secs": row["duration_secs"],
                "error": row["error"],
                "environment": row["environment"],
                "gpu_environment": row["gpu_environment"],
            }
            name = f"{_safe(row['task'])}-{_safe(row['agent'])}-{_safe(row['model'])}.json"
            (out_dir / name).write_text(json.dumps(payload), encoding="utf-8")
        _log(f"wrote {len(rows)} cheat result file(s)")
        return

    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault((row["task"], row["agent"], row["model"]), []).append(row)
    written = 0
    for group in groups.values():
        group.sort(key=lambda row: row["_sort"])
        for index, row in enumerate(group, start=1):
            payload = {
                "task": row["task"],
                "agent": row["agent"],
                "model": row["model"],
                "trial": index,
                "reward": row["reward"],
                "invalid": row["invalid"],
                "rewards": row["rewards"],
                "cost_usd": row["cost_usd"],
                "duration_secs": row["duration_secs"],
                "error": row["error"],
                "trial_name": row["trial_name"],
                "environment": row["environment"],
                "gpu_environment": row["gpu_environment"],
            }
            name = (
                f"{_safe(row['task'])}-{_safe(row['agent'])}-"
                f"{_safe(row['model'])}-{index}.json"
            )
            (out_dir / name).write_text(json.dumps(payload), encoding="utf-8")
            written += 1
    _log(f"wrote {written} result file(s) across {len(groups)} (task, agent, model) group(s)")


def _published_sources(work: Path, meta: dict[str, Any]) -> list[Path]:
    """What _publish copies to the volume under its own name."""
    return [
        *(work / name for name in (HARBOR_OUTPUT_DIR, trial_meta.results_dir(meta),
                                   trial_meta.ANALYZE_RESULTS_DIR, trial_meta.TIMELINES_DIR)),
        work / "harbor-run.log",
        *sorted(work.glob("harbor-run-fallback*.log")),
        work / REPLACED_TRIALS_DIR,
        *sorted(work.glob("harbor-analyze*.log")),
        *sorted(work.glob("harbor-timeline*.log")),
    ]


CALIBRATION_HARBOR_JOBS = ("harbor-primary-output", "harbor-test-output")


def _calibration_sources(work: Path, meta: dict[str, Any]) -> list[tuple[Path, Path]]:
    """Each calibration repetition's Harbor jobs and step logs, with the path
    _publish copies each to, relative to the job directory."""
    if meta["kind"] not in trial_meta.CALIBRATION_KINDS:
        return []
    pairs = []
    for entry in meta["calibration_runs"]:
        cell = work / f"calibration-{entry['run']}"
        target = Path(trial_meta.results_dir(meta)) / str(entry["run"])
        pairs += [(cell / name, target / name) for name in CALIBRATION_HARBOR_JOBS]
        pairs += [(log, target / log.name) for log in sorted(cell.glob("*.log"))]
    return pairs


def _backstop_sources(work: Path, meta: dict[str, Any]) -> list[Path]:
    """Everything _publish copies, wherever it copies it to."""
    return [*_published_sources(work, meta), *(source for source, _ in _calibration_sources(work, meta))]


def _hidden_model() -> str:
    """The hidden model's real ID, or "" when the runner was not given one."""
    return os.environ.get(HIDDEN_MODEL_ENV, "").strip()


RECOVERY_CONTEXT = ".recovery-redaction.json"


def _save_recovery_context(work: Path) -> None:
    """Private-only original secrets, retained so rotation cannot defeat recovery scrubbing."""
    data = {"hidden_model": _hidden_model(), "credentials": [
        *(os.environ.get(name, "").strip() for name in REDACTED_CREDENTIALS),
        *_minted_tokens,
    ]}
    target = work / RECOVERY_CONTEXT
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(data))
    temporary.chmod(0o600)
    temporary.replace(target)


def _remember_token(work: Path, meta: dict, token: str) -> None:
    _minted_tokens.add(token)
    if meta.get("modal_app"):
        # Commit before the token can reach a sandbox or its logs. Failure
        # aborts admission to Harbor, which also revokes the unused token.
        _save_recovery_context(work)
        work_volume.commit()


def _credential_matcher(extra=()) -> Any:
    """A matcher for every REDACTED_CREDENTIALS value that is set, and every
    relay token minted for this job, or None.

    Values shorter than the scrubber's minimum are left out, as the scrubber
    leaves them out: a short value such as an App id would shred ordinary text.
    """
    set_values = (os.environ.get(name, "").strip() for name in REDACTED_CREDENTIALS)
    values = sorted({value for value in (*set_values, *_minted_tokens, *extra) if len(value) >= scrub.MIN_SECRET_LENGTH})
    return scrub.Secrets(values) if values else None


def _backstop(work: Path, meta: dict[str, Any], sources: list[Path] | None = None,
              held: Any = None, recovery_context: dict | None = None) -> bool:
    """Clean everything _publish copies, or just *sources*: the hidden model's
    real ID becomes its alias and each runner credential [REDACTED].

    Archives and databases holding a match, or that cannot be searched, and
    files that cannot be read or rewritten, are deleted (withheld, failed).
    Links and special files are deleted unfollowed (removed), so neither the
    judge nor _publish can read through one to the runner's files; that holds
    with no value or credential to rewrite too. A rewrite means the relay let
    the ID through, or Harbor saved a key, so the counts are logged; a value
    never is. *held*, a scrub.Held, records each path held back. Never fatal:
    a failure is logged by its class alone, since its message could hold a
    value, and returns False.
    """
    sources = _backstop_sources(work, meta) if sources is None else sources
    value = recovery_context["hidden_model"] if recovery_context is not None else _hidden_model()
    aliased = redacted = [0] * len(scrub.Aliased._fields)
    try:
        if value:
            for source in sources:
                aliased = [a + b for a, b in zip(
                    aliased, scrub.alias_tree(str(source), value, HIDDEN_MODEL_ALIAS, held=held))]
        credentials = (_credential_matcher(recovery_context["credentials"])
                       if recovery_context is not None else _credential_matcher())
        for source in sources:
            # With nothing to redact, the pass still deletes links.
            counts = (scrub.redact_tree(str(source), credentials, held=held) if credentials
                      else scrub.remove_links(str(source), held=held))
            redacted = [a + b for a, b in zip(redacted, counts)]
    except Exception as exc:
        _log(f"backstop failed ({type(exc).__name__}); continuing without it")
        return False
    if value:
        _log("backstop rewrote {} file(s), skipped {}, withheld {}, failed {}, removed {} link(s)".format(*aliased))
    else:
        # REQUIRED_CREDENTIALS normally stops a job before it gets here.
        _log(f"alias skipped: {HIDDEN_MODEL_ENV} is not set")
    if credentials:
        _log("backstop redacted {} file(s), skipped {}, withheld {}, failed {}, removed {} link(s)".format(*redacted))
    elif redacted[-1]:
        _log(f"backstop removed {redacted[-1]} link(s)")
    return True


def _withheld_notice(*, complete: bool, withheld: int, dropped: int) -> str:
    """What the PR is told the backstop held back: counts, never a value.

    *withheld* counts files the backstop deleted, or could neither clean nor
    delete (publish skips those). *dropped* counts files in sources other than
    the trials and analysis that publish left out because their own pass
    failed. Every line starts with NOTICE_PREFIX.
    """
    lines = []
    if not complete:
        lines.append("the trial output was not published because the backstop failed.")
    if dropped:
        lines.append(f"{dropped} other file(s) were not published because they could not be cleaned.")
    if withheld:
        lines.append(f"{withheld} file(s) withheld from published trial output.")
    return "\n".join(NOTICE_PREFIX + line for line in lines)


def _notice_first(detail: str) -> str:
    """*detail* with the backstop's notice lines moved to the front.

    The callback truncates the detail, and a reconciler note or a traceback
    ahead of the notice could push it out.
    """
    lines = detail.splitlines()
    return "\n".join([line for line in lines if line.startswith(NOTICE_PREFIX)]
                     + [line for line in lines if not line.startswith(NOTICE_PREFIX)])


def _file_count(path: Path) -> int:
    """The files at or under *path*, without following links."""
    if not os.path.lexists(path):
        return 0
    if not stat.S_ISDIR(path.lstat().st_mode):
        return 1
    return sum(len(files) for _, _, files in os.walk(path))


def _scrub_detail(detail: str) -> str:
    """*detail* with the hidden model's real ID rewritten to its alias and each
    runner credential to [REDACTED], as the backstop rewrites files."""
    value = _hidden_model()
    try:
        if value:
            detail = scrub.alias_text(detail, value, HIDDEN_MODEL_ALIAS)
        credentials = _credential_matcher()
        return scrub.redact_text(detail, credentials) if credentials else detail
    except Exception as exc:
        _log(f"could not clean the failure detail ({type(exc).__name__}); withholding it")
        return "The job failed; its detail was withheld."


def _publish(work: Path, job_dir: Path, meta: dict[str, Any], complete: bool = True,
             held: Any = None, *, recovery_context: dict | None = None) -> int:
    """Copy outputs to the volume and commit, before anyone is told to look.

    Only regular files and directories are copied. A link is never followed:
    one in a trial could point at runner-side files (/proc/self/environ), and
    the backstop does not search what a link points at.

    Unless the last backstop pass was *complete*, the trials and the analysis
    are withheld, and each other source is published only once a backstop
    pass over it alone completes. Returns how many files in those other
    sources were left out. A path in *held* (a scrub.Held) that the backstop
    could neither clean nor delete is never copied. Recovery's original
    redaction context also applies to every fallback pass after rotation.
    """
    job_dir.mkdir(parents=True, exist_ok=True)
    held = scrub.Held() if held is None else held
    # (source, where it goes under job_dir)
    pairs = [(source, Path(source.name)) for source in _published_sources(work, meta)]
    pairs += _calibration_sources(work, meta)
    dropped = 0
    if not complete:
        _log("publish withheld trial output: backstop failed")
        # Timelines quote trajectory text, so they are withheld with the trials.
        trials = {work / HARBOR_OUTPUT_DIR, work / trial_meta.ANALYZE_RESULTS_DIR,
                  work / trial_meta.TIMELINES_DIR, work / REPLACED_TRIALS_DIR}
        cleaned = []
        for source, target in pairs:
            if source in trials or source.name in CALIBRATION_HARBOR_JOBS:
                continue
            if _backstop(work, meta, [source], held=held, recovery_context=recovery_context):
                cleaned.append((source, target))
            else:
                dropped += _file_count(source)
        pairs = cleaned
    skipped = 0

    def regular(path: Path) -> bool:
        mode = path.lstat().st_mode
        return stat.S_ISREG(mode) or stat.S_ISDIR(mode)

    def unsafe(directory: str, names: list[str]) -> set[str]:
        nonlocal skipped
        links = {name for name in names if not regular(Path(directory) / name)}
        skipped += len(links)
        return links | {name for name in names if os.path.join(directory, name) in held.kept}

    # Calibration keeps Harbor jobs outside HARBOR_OUTPUT_DIR; they are copied
    # under its results directory, even if a step failed before result
    # extraction or synthesis, so the collector can publish captured
    # submissions and diagnostic evidence.
    for source, target in pairs:
        if not os.path.lexists(source) or str(source) in held.kept:
            continue
        destination = job_dir / target
        if not regular(source):
            skipped += 1
        elif source.is_dir():
            shutil.copytree(source, destination, ignore=unsafe, dirs_exist_ok=True)
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, destination)
    if skipped:
        _log(f"publish skipped {skipped} link(s) or special file(s)")
    # From the published copy, which the backstop and link filter already passed.
    published = job_dir / trial_meta.TIMELINES_DIR
    if published.is_dir():
        _index_timelines(job_dir.name, published, job_dir / trial_meta.META_NAME)
    volume.commit()
    _log(f"published outputs to {job_dir}")
    return dropped


def _index_timelines(run_id: str, timelines: Path, meta_path: Path) -> list[str]:
    """Copy timeline outputs and the job's meta.json under TIMELINE_INDEX_DIR/<run_id>/.

    The index is never archived, so the job's timelines stay readable after its
    directory moves into an archive. Returns the volume paths written; the
    caller commits.
    """
    base = Path(trial_meta.TIMELINE_INDEX_DIR) / run_id
    target = Path(JOBS_MOUNT) / base
    shutil.copytree(timelines, target / trial_meta.TIMELINES_DIR, dirs_exist_ok=True)
    if meta_path.is_file():
        shutil.copy(meta_path, target / trial_meta.META_NAME)
    return sorted(str(base / trial_meta.TIMELINES_DIR / path.relative_to(timelines))
                  for path in timelines.rglob("*") if path.is_file())


def _write_status(job_dir: Path, payload: dict[str, Any]) -> None:
    try:
        job_dir.mkdir(parents=True, exist_ok=True)
        (job_dir / trial_meta.STATUS_NAME).write_text(json.dumps(payload, indent=2), encoding="utf-8")
        volume.commit()
    except Exception as exc:  # never let bookkeeping sink a finished run
        _log(f"could not write {trial_meta.STATUS_NAME}: {exc}")


# --------------------------------------------------------------------------- #
# Telling GitHub
# --------------------------------------------------------------------------- #


def _api(method: str, path: str, *, token: str, body: dict[str, Any] | None = None):
    request = urllib.request.Request(
        f"{GITHUB_API}{path}",
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": APP_NAME,
            **({"Content-Type": "application/json"} if body is not None else {}),
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        raw = response.read()
    return json.loads(raw) if raw else None


def _installation_token(repo: str) -> str:
    """Mint a fresh installation token for the GitHub App.

    A token minted by the dispatching workflow would have expired hours ago, so
    the App's private key lives in a Modal secret and the token is minted here,
    at the moment it is needed.
    """
    import jwt

    now = int(_now())
    assertion = jwt.encode(
        {"iat": now - 60, "exp": now + 540, "iss": os.environ["APP_ID"]},
        os.environ["APP_PRIVATE_KEY"],
        algorithm="RS256",
    )
    installation = _api("GET", f"/repos/{repo}/installation", token=assertion)
    minted = _api(
        "POST",
        f"/app/installations/{installation['id']}/access_tokens",
        token=assertion,
        body={},
    )
    return minted["token"]


def _dispatch(meta: dict[str, Any], payload: dict[str, Any]) -> None:
    repo = meta["repo"]
    token = _installation_token(repo)
    _api(
        "POST",
        f"/repos/{repo}/dispatches",
        token=token,
        body={"event_type": trial_meta.event_type(meta), "client_payload": payload},
    )


def _notify(
    run_id: str,
    meta: dict[str, Any],
    *,
    status: str,
    detail: str,
    call_id: str,
    source: str,
) -> bool:
    """Fire the callback that resumes the workflow, and record that we did.

    On unrecoverable failure the job is deliberately left un-reported, so the
    reconciler tries again on its next pass rather than the run being lost.
    """
    payload = trial_meta.client_payload(
        meta, status=status, detail=_notice_first(detail), modal_call_id=call_id, source=source
    )
    for attempt in range(1, NOTIFY_ATTEMPTS + 1):
        try:
            _dispatch(meta, payload)
            _record(run_id, reported=True, reported_at=_now(), status=status,
                    reported_by=source)
            _log(f"dispatched {trial_meta.event_type(meta)} for {run_id} ({status})")
            return True
        # Deliberately broad. A finished job must not be lost to the callback
        # failing, whatever the reason -- an HTTP error, an unparseable App key,
        # a JSON surprise. The results are already on the volume; the worst
        # acceptable outcome is that the reconciler announces them later.
        except Exception as exc:
            _log(f"callback attempt {attempt}/{NOTIFY_ATTEMPTS} failed: "
                 f"{type(exc).__name__}: {exc}")
            if attempt < NOTIFY_ATTEMPTS:
                time.sleep(min(60, 2**attempt))
    _log(f"could not reach GitHub for {run_id}; leaving it for the reconciler")
    _page_outage("github", meta, "io1 trial runner cannot report a finished run",
                 f"repository_dispatch failed {NOTIFY_ATTEMPTS} times; the reconciler retries "
                 "every 15 minutes", stage="dispatch")
    return False


def _page_outage(dependency: str, meta: dict[str, Any], title: str, detail: str,
                 stage: str | None = None, impact: str = "outage") -> None:
    """Alert on a terminal infra failure of this job. Never raises.

    The stage is the job's kind (`run`, `cheat`, ...) unless given, so one
    alert collects every job that failed the same way. A `degraded` *impact*
    posts to the Ops channel. So does an `outage` for one PR: it pages only
    once *dependency* has failed for three PRs or jobs within 30 minutes,
    counted in `alert_window` (tools/alerts/burst.py).
    """
    try:
        pr = str(meta.get("pr_number") or "")
        repo = str(meta.get("repo") or "")
        # Scrub, then cut: a cut first could halve a secret, and the scrubber
        # matches only whole values. The end of a traceback names the error;
        # the sender keeps 2,000 characters.
        clean = _scrub_detail(detail)
        clean = clean if len(clean) <= 1800 else "..." + clean[-1800:]
        alert = {
            "dependency": dependency,
            "stage": stage or str(meta.get("kind") or "run"),
            "impact": impact,
            "title": f"{title} (PR #{pr})" if pr else title,
            "description": f"job {meta.get('run_id', '')}: {clean}",
            "subject": pr or None,
            "source_url": f"https://github.com/{repo}/pull/{pr}" if repo and pr else None,
        }
        burst.page_or_log(alert, window=alert_window, now=_now(), send=incident_io.send_alert,
                          fallback_subject=f"job-{meta.get('run_id', '')}")
    except Exception as exc:
        _log(f"could not page for {meta.get('run_id', '')}: {type(exc).__name__}")


def _record(run_id: str, **fields: Any) -> None:
    """Merge fields into the tracking entry the reconciler reads."""
    try:
        entry = runs.get(run_id) or {}
        entry.update(fields)
        runs[run_id] = entry
    except Exception as exc:
        _log(f"could not update tracking entry for {run_id}: {exc}")


# --------------------------------------------------------------------------- #
# Making sure nothing is left hanging
# --------------------------------------------------------------------------- #


@app.function(
    image=IMAGE,
    schedule=modal.Period(minutes=RECONCILE_EVERY_MIN) if APP_NAME == trial_meta.APP_NAME else None,
    volumes={JOBS_MOUNT: volume, WORK_MOUNT: work_volume},
    secrets=SECRETS,
    timeout=RECONCILE_TIMEOUT_SEC,
)
def reconcile() -> list[dict[str, Any]]:
    """Report any job whose function stopped without reporting for itself.

    The happy path never needs this. It exists for the paths that cannot report:
    a Modal timeout, an OOM kill, a container that vanished, a spawn that never
    happened, or a callback GitHub refused. Without it, one of those leaves the
    PR comment saying "running" forever.

    It then terminates the sandboxes those same paths leave behind: a Harbor
    process that dies takes nothing down with it.

    Each run costs a remote call, and the registry holds thousands of delivered
    runs, so the pass works to a time budget (AF-98). It visits the runs that may
    still owe a callback first, then the delivered runs old enough to forget,
    and resumes each tier where the last pass stopped.
    """
    now = _now()
    started = time.monotonic()
    entries = {run_id: entry for run_id, entry in runs.items() if isinstance(entry, dict)}
    queue = _reconcile_queue(entries, now, _read_cursor())
    actions: list[dict[str, Any]] = []
    reached: dict[str, str] = {}
    for index, (tier, run_id, entry) in enumerate(queue):
        if time.monotonic() - started >= RECONCILE_RUNS_SEC:
            _log(f"reconcile: time budget spent after {index} of {len(queue)} due run(s); "
                 f"the next pass resumes here")
            _write_cursor(reached, done=RECONCILE_TIERS[:RECONCILE_TIERS.index(tier)])
            break
        reached[tier] = run_id
        action = _route_reconcile(run_id, entry, now)
        if action:
            actions.append({"run_id": run_id, **action})
            _log(f"reconcile {run_id}: {action}")
    else:
        _write_cursor({}, done=RECONCILE_TIERS)
    if not actions:
        _log(f"reconcile: {len(entries)} tracked job(s), {len(queue)} due, nothing to do")
    remaining = RECONCILE_SWEEP_UNTIL_SEC - (time.monotonic() - started)
    actions.extend(_sweep_volume(now, budget_sec=max(0.0, remaining)))
    actions.extend(_reap_sandboxes(now))
    return actions


def _reconcile_queue(
    entries: dict[str, dict[str, Any]], now: float, cursor: dict[str, str],
) -> list[tuple[str, str, dict[str, Any]]]:
    """Order one pass: runs that may owe a callback or cleanup, then old delivered runs.

    A delivered run inside its retention window needs nothing yet and is left
    out, as is a job queued for xAI capacity: the dispatcher owns it until it
    has a runner. Within a tier runs go in id order, starting after the run the
    last pass stopped at, so every run gets a turn however long the tier is.
    """
    tiers: dict[str, list[str]] = {tier: [] for tier in RECONCILE_TIERS}
    for run_id, entry in entries.items():
        if entry.get("status") == xai_queue.QUEUED:
            continue
        if not entry.get("reported") or entry.get("sandbox_cleanup_pending"):
            tiers["owed"].append(run_id)
            continue
        try:
            delivered_for = now - float(entry["reported_at"])
        except (KeyError, TypeError, ValueError):
            delivered_for = float("inf")
        if delivered_for > RETAIN_REPORTED_SEC:
            tiers["forget"].append(run_id)
    queue: list[tuple[str, str, dict[str, Any]]] = []
    for tier, run_ids in tiers.items():
        run_ids.sort()
        after = cursor.get(tier)
        if after is not None:
            run_ids = [r for r in run_ids if r > after] + [r for r in run_ids if r <= after]
        queue.extend((tier, run_id, entries[run_id]) for run_id in run_ids)
    return queue


def _read_cursor() -> dict[str, str]:
    try:
        stored = {tier: reconcile_cursor.get(tier) for tier in RECONCILE_TIERS}
        return {tier: str(run_id) for tier, run_id in stored.items() if run_id is not None}
    except Exception as exc:
        _log(f"reconcile: could not read the cursor, starting from the first run: {exc}")
        return {}


def _write_cursor(reached: dict[str, str], *, done: tuple[str, ...]) -> None:
    """Restart finished tiers from the top; resume the others after the last run reached."""
    try:
        for tier in done:
            reconcile_cursor.pop(tier, None)
        for tier, run_id in reached.items():
            if tier not in done:
                reconcile_cursor[tier] = run_id
    except Exception as exc:
        _log(f"reconcile: could not save the cursor: {exc}")


def _route_reconcile(run_id: str, entry: dict[str, Any], now: float) -> dict | None:
    """Interpret running jobs with their original worker, including after rollback."""
    version = entry.get("modal_version")
    if version:
        try:
            return modal.Function.from_name(
                entry.get("modal_app") or trial_meta.APP_NAME, "reconcile_job", version=version,
                environment_name="inference-optimization-1",
            ).remote(run_id=run_id)
        except Exception as exc:
            _log(f"cannot reconcile {run_id} with version {version}: {exc}")
            if isinstance(exc, modal.exception.NotFoundError):
                # Deployments can expire while jobs still run; do not mistake that for worker loss.
                # A job that never got a call id has no deadline; its spawn grace stands in.
                # A queued one is left to the dispatcher, which fails it on this same error.
                unspawned = (not entry.get("call_id") and entry.get("status") != xai_queue.QUEUED
                             and _spawn_grace_over(entry, now))
                if (entry.get("reported") or _recorded_status(run_id)
                        or _worker_finished(entry.get("call_id")) or unspawned
                        or now > float(entry.get("deadline_ts") or float("inf"))):
                    _log(f"reconciling {run_id} with the current worker: version {version} unavailable")
                    return _reconcile_one(run_id, entry, now)
            return {"action": "reconcile-unavailable", "version": version}
    return _reconcile_one(run_id, entry, now)


@app.function(image=IMAGE, volumes={JOBS_MOUNT: volume, WORK_MOUNT: work_volume}, secrets=SECRETS, timeout=300)
def reconcile_job(run_id: str) -> dict | None:
    """Stable entry point for the scheduler to call a version-pinned reconciler."""
    volume.reload()
    entry = runs.get(run_id)
    return _reconcile_one(run_id, entry, _now()) if isinstance(entry, dict) else None


# --------------------------------------------------------------------------- #
# Dispatching queued xAI jobs
# --------------------------------------------------------------------------- #


@app.function(
    image=IMAGE,
    schedule=modal.Period(minutes=DISPATCH_EVERY_MIN) if APP_NAME == trial_meta.APP_NAME else None,
    volumes={JOBS_MOUNT: volume, WORK_MOUNT: work_volume},
    secrets=SECRETS,
    timeout=5 * 60,
    max_containers=1,
)
def dispatch_queue() -> list[dict[str, Any]]:
    """Drain legacy queued xAI jobs without a concurrency cap; drop closed PRs.

    New submissions spawn immediately; older releases may have queued jobs. Each job
    runs the release that staged it, whichever release runs this pass. The
    queue rules live in `xai_queue`; this wires them to Modal and GitHub. The PR
    comment edits are cosmetic, so a GitHub error there is logged and the pass
    goes on. Every pass then publishes the queue snapshot, queued jobs or not.
    """
    tokens: dict[str, str] = {}

    def token(repo: str) -> str:
        if repo not in tokens:
            tokens[repo] = _installation_token(repo)
        return tokens[repo]

    try:
        actions = xai_queue.dispatch_pass(
            runs,
            now=_now(),
            spawn=lambda run_id: xai_queue.spawn(runs, run_id, environment=DISPATCH_ENVIRONMENT,
                                                 now=_now()),
            pr_open=lambda repo, pr: _pr_open(repo, pr, token),
            restore_comment=lambda run_id, entry: _restore_status_comment(run_id, entry, token),
            drop=lambda run_id, entry: _edit_status_comment(
                run_id, entry, token,
                lambda body: status_comment.to_running(body, f"\n{DROPPED_LINE}\n")),
            fail=_fail_dispatch,
        )
    finally:
        _write_queue_snapshot()
    for action in actions:
        _log(f"dispatch {action['run_id']}: {action}")
    return actions


def _write_queue_snapshot() -> None:
    """Replace `xai-queue.json` at the jobs volume root; logs and returns on any error.

    The HDE metrics page reads this file, so it never unpickles a Modal Dict
    value. The rename keeps a reader from seeing half a file.
    """
    try:
        body = json.dumps(xai_queue.snapshot(dict(runs.items()), _now(),
                                             log=_log),
                          allow_nan=False)
        root = Path(JOBS_MOUNT)
        temp = root / f".{xai_queue.SNAPSHOT_NAME}.tmp"
        temp.write_text(body)
        temp.replace(root / xai_queue.SNAPSHOT_NAME)
        volume.commit()
    except Exception as exc:
        _log(f"dispatch: could not write the xAI queue snapshot: {type(exc).__name__}: {exc}")


def _pr_open(repo: str, pr: Any, token) -> bool:
    """Whether the PR is open. True when GitHub cannot say, so a blip drops nothing."""
    try:
        return _api("GET", f"/repos/{repo}/pulls/{pr}", token=token(repo))["state"] == "open"
    except Exception as exc:
        _log(f"dispatch: could not read {repo}#{pr}, keeping its jobs queued: "
             f"{type(exc).__name__}: {exc}")
        return True


def _restore_status_comment(run_id: str, entry: dict[str, Any], token) -> None:
    """Put back the running line `submit.py` swapped for Queued, if it saved one."""
    running = entry.get("running_line")
    if running:
        _edit_status_comment(run_id, entry, token,
                             lambda body: status_comment.to_running(body, running))


def _edit_status_comment(run_id: str, entry: dict[str, Any], token, change) -> None:
    """Rewrite the job's sticky PR comment with *change*; logs and returns on any error."""
    header = entry.get("status_comment_header")
    if not header:
        return
    try:
        meta = entry["notify_meta"]
        repo, pr = meta["repo"], meta["pr_number"]
        comment, page = None, 1
        while comment is None:
            comments = _api("GET", f"/repos/{repo}/issues/{pr}/comments?per_page=100&page={page}",
                            token=token(repo)) or []
            comment = status_comment.find(comments, header)
            if len(comments) < 100:
                break
            page += 1
        if comment is None:
            _log(f"dispatch {run_id}: no sticky comment {header!r} on {repo}#{pr} to edit")
            return
        body = change(comment["body"])
        if body != comment["body"]:
            _api("PATCH", f"/repos/{repo}/issues/comments/{comment['id']}",
                 token=token(repo), body={"body": body})
    except Exception as exc:
        _log(f"dispatch {run_id}: could not edit the PR comment: {type(exc).__name__}: {exc}")


def _fail_dispatch(run_id: str, entry: dict[str, Any], why: str) -> None:
    """Report a queued job whose release can no longer start it, so the queue moves on.

    If the report itself fails, the entry stays `dispatching` with no call id,
    and the reconciler fails it later.
    """
    try:
        volume.reload()
        _report_failure(run_id, entry, entry["notify_meta"], why,
                        source=trial_meta.BY_DISPATCHER)
    except Exception as exc:
        _log(f"dispatch {run_id}: could not report the failed spawn: {type(exc).__name__}: {exc}")


@app.function(
    image=IMAGE, schedule=modal.Period(minutes=5) if APP_NAME == trial_meta.APP_NAME else None,
    volumes={JOBS_MOUNT: volume, WORK_MOUNT: work_volume}, timeout=15 * 60, max_containers=1,
)
def archive_published_jobs() -> list[dict[str, Any]]:
    """Archive independently of slow worker reconciliation."""
    now = _now()
    return _sweep_volume(now) + _sweep_private_work(now)


def _sweep_volume(now: float, budget_sec: float = 10 * 60) -> list[dict[str, Any]]:
    """Move published terminal jobs to verified, rotating archive volumes."""
    moved: list[dict[str, Any]] = []
    root = Path(JOBS_MOUNT)
    store = job_archive.Store()
    deadline = time.monotonic() + budget_sec
    try:
        volume.reload()
        job_dirs = [path for path in root.iterdir() if path.is_dir() and path.name.isdigit()]
    except Exception as exc:
        _log(f"could not list {root}: {exc}")
        return moved
    for job_dir in job_dirs:
        if time.monotonic() >= deadline:
            break
        try:
            if publication.read(job_dir) is None and store.lookup(job_dir.name) is None:
                continue
            # Serialize this job with other scheduler versions/reconciliation.
            with store.job_lock(job_dir.name) as acquired:
                if not acquired:
                    continue
                location = job_archive.archive(job_dir, store, entry=runs.get(job_dir.name))
                if location:
                    volume.commit()
                    moved.append({"run_id": job_dir.name, "action": "archived", "volume": location["volume"]})
                    _log(f"archived {job_dir.name} to {location['volume']}")
        except Exception as exc:
            _log(f"could not archive {job_dir}: {exc}")
    return moved


def _sweep_private_work(now: float) -> list[dict[str, Any]]:
    """Expire checkpoints independently of the already-archived /jobs tree."""
    removed: list[dict[str, Any]] = []
    store = job_archive.Store()
    deadline = time.monotonic() + 4 * 60
    try:
        work_volume.reload()
        directories = list(Path(WORK_MOUNT).iterdir())
    except Exception as exc:
        _log(f"could not list private checkpoints: {type(exc).__name__}")
        return removed
    for directory in directories:
        if time.monotonic() >= deadline:
            break
        if directory.is_symlink() or not directory.is_dir() or not re.fullmatch(r"[1-9][0-9]*", directory.name):
            continue
        rid = directory.name
        try:
            # Serialize with submission, archival and re-collection restores.
            with store.job_lock(rid) as acquired:
                if not acquired:
                    continue
                published = store.published_at(rid)
                if published is None or now - published <= RETAIN_PRIVATE_WORK_SEC:
                    continue
                entry = runs.get(rid)
                if entry is not None:
                    if (not isinstance(entry, dict) or not entry.get("reported")
                            or entry.get("status") not in ("succeeded", "failed")
                            or entry.get("sandbox_cleanup_pending")
                            or not _worker_finished(entry.get("call_id"))):
                        continue
                else:
                    # Registry entries expire before private checkpoints. A
                    # validated receipt plus terminal durable status remains.
                    archived = store.lookup(rid)
                    status = (archived["records"]["status.json"] if archived else
                              json.loads(store.read_active_file(rid, "status.json")))
                    if (status.get("state") or status.get("status")) not in ("succeeded", "failed"):
                        continue
                shutil.rmtree(directory)
                work_volume.commit()
                removed.append({"run_id": rid, "action": "checkpoint-expired"})
        except Exception as exc:
            _log(f"could not expire private checkpoint {rid}: {type(exc).__name__}")
    return removed


def _reap_sandboxes(now: float) -> list[dict[str, Any]]:
    """Terminate the sandboxes no live run owns, so an orphan costs minutes, not a day.

    Any failure to read the state reaps nothing: the sweep only acts on what it
    can see, and a partial view is not evidence that a run has gone.
    """
    environment = reaper.current_environment()
    if not environment:
        _log("reaper: could not tell which Modal environment this is; reaping nothing")
        return []
    try:
        entries = dict(runs.items())
        jobs = reaper.jobs_from_registry(entries, _job_meta, now)
        sandboxes = reaper.list_running(environment)
    except Exception as exc:
        _log(f"reaper: could not read the runs or the sandboxes, reaping nothing: "
             f"{type(exc).__name__}: {exc}")
        return []
    swept = reaper.sweep(sandboxes, jobs, now,
                         terminate=reaper.terminate if REAP_SANDBOXES else None, log=_log)
    action = "reaped" if REAP_SANDBOXES else "would reap"
    return [{"sandbox_id": sandbox_id, "action": action} for sandbox_id in swept["reaped"]]


def _job_meta(run_id: str) -> dict[str, Any]:
    path = Path(JOBS_MOUNT) / run_id / trial_meta.META_NAME
    if path.exists():
        return trial_meta.load_meta(path)
    archived = job_archive.Store().lookup(run_id)
    if archived:
        return archived["records"]["meta.json"]
    raise FileNotFoundError(path)


def _worker_finished(call_id: str | None) -> bool:
    """Require positive worker-state evidence before deleting orphan sandboxes."""
    if not call_id:
        return False
    from modal.types import InputStatus

    terminal = {InputStatus.SUCCESS, InputStatus.FAILURE, InputStatus.INIT_FAILURE,
                InputStatus.TERMINATED, InputStatus.TIMEOUT}
    try:
        graph = modal.FunctionCall.from_id(call_id).get_call_graph()
        inputs = [node for node in graph if node.function_call_id == call_id]
        return bool(inputs) and all(node.status in terminal for node in inputs)
    except Exception as exc:
        _log(f"could not confirm worker completion for {call_id}: {type(exc).__name__}")
        return False


def _spawn_grace_over(entry: dict[str, Any], now: float) -> bool:
    """Whether a job with no call id has had `SPAWN_GRACE_SEC` to get one."""
    since = entry.get("dispatching_at") or entry.get("registered_at")
    return now - float(since or now) > SPAWN_GRACE_SEC


def _reconcile_one(run_id: str, entry: dict[str, Any], now: float) -> dict[str, Any] | None:
    if entry.get("status") == xai_queue.QUEUED:
        # Waiting for xAI capacity, for as long as that takes. No runner exists
        # yet, so there is nothing to report or clean up.
        return None
    if entry.get("sandbox_cleanup_pending"):
        # A callback may report an API error or a failed cancellation. Neither
        # proves that the worker stopped. Keep its sandboxes until it confirms
        # completion itself or Modal reports a terminal input state.
        ready = entry.get("sandbox_cleanup_ready") or _worker_finished(entry.get("call_id"))
        if ready:
            _record(run_id, sandbox_cleanup_ready=True)
            _cleanup_sandboxes(entry["notify_meta"])
        if entry.get("reported") and runs.get(run_id, {}).get("sandbox_cleanup_pending"):
            return {"action": "cleanup-pending", "run_id": run_id}
    if entry.get("reported"):
        if entry.get("status") == xai_queue.DROPPED:
            # Its PR closed while it was queued, so nothing is ever published.
            published = float(entry.get("reported_at") or now)
        else:
            published = publication.read(Path(JOBS_MOUNT) / run_id)
            if published is None:
                archived = job_archive.Store().lookup(run_id)
                published = archived.get("published_at") if archived else None
        if published is None:
            return {"action": "awaiting-publication", "run_id": run_id}
        if now - published > RETAIN_REPORTED_SEC:
            try:
                del runs[run_id]
            except KeyError:
                pass
            return {"action": "forgotten"}
        return None

    meta = entry.get("notify_meta")
    if not meta:
        return {"action": "skipped", "why": "entry carries no callback metadata"}

    call_id = entry.get("call_id")
    if not call_id:
        if not _spawn_grace_over(entry, now):
            return None
        if entry.get("status") == xai_queue.DISPATCHING:
            # A spawn the dispatcher could not confirm. Had the runner started,
            # `run_job` would have recorded its call id.
            return _report_failure(
                run_id, entry, meta,
                "the dispatcher started handing this job to Modal but no runner "
                "ever started",
            )
        return _report_failure(
            run_id, entry, meta,
            "the workflow registered this job but never spawned the Modal "
            "function; the dispatching job most likely died first",
        )

    try:
        result = modal.FunctionCall.from_id(call_id).get(timeout=0)
    except modal.exception.OutputExpiredError:
        recorded = _recorded_status(run_id)
        if recorded:
            return _report_recorded(
                run_id, entry, meta, recorded,
                RuntimeError("its result expired before it was collected"),
            )
        return _report_failure(
            run_id, entry, meta,
            "the Modal function's result expired before it was collected",
        )
    except TimeoutError:
        # Still running. Modal enforces the function timeout itself, so passing
        # the deadline here means the call is wedged rather than merely slow.
        if now > float(entry.get("deadline_ts") or (now + 1)):
            try:
                modal.FunctionCall.from_id(call_id).cancel(terminate_containers=True)
            except Exception as exc:
                _log(f"could not cancel {call_id}: {exc}")
            return _report_failure(
                run_id, entry, meta,
                f"the Modal function passed its deadline without finishing "
                f"(call {call_id}); it has been cancelled",
            )
        return None
    except Exception as exc:
        # The call died, but the trials may well have finished first: the
        # function publishes results and writes status.json before it reports.
        # Believe that record over the process's fate, or a successful run gets
        # announced as a failure.
        recorded = _recorded_status(run_id)
        if recorded:
            return _report_recorded(run_id, entry, meta, recorded, exc)
        return _report_failure(
            run_id, entry, meta,
            f"the Modal function died without reporting: "
            f"{type(exc).__name__}: {exc}",
        )

    # It returned but never reported, so its own callback could not get through.
    status = trial_meta.FAILED
    detail = "the Modal function finished but could not reach GitHub"
    if isinstance(result, dict):
        status = result.get("status") or status
        detail = result.get("detail") or detail
    reported = _notify(
        run_id, meta, status=status, detail=detail,
        call_id=str(call_id), source=trial_meta.BY_RECONCILER,
    )
    return {"action": "reported", "status": status, "delivered": reported}


def _recorded_status(run_id: str) -> dict[str, Any] | None:
    """The terminal state the function wrote to the volume, if it got that far."""
    try:
        volume.reload()
        path = Path(JOBS_MOUNT) / run_id / trial_meta.STATUS_NAME
        if path.exists():
            recorded = json.loads(path.read_text(encoding="utf-8"))
        else:
            archived = job_archive.Store().lookup(run_id)
            recorded = archived["records"]["status.json"] if archived else None
    except Exception:
        return None
    if isinstance(recorded, dict) and recorded.get("status") in trial_meta.STATUSES:
        return recorded
    return None


def _report_recorded(
    run_id: str,
    entry: dict[str, Any],
    meta: dict[str, Any],
    recorded: dict[str, Any],
    exc: BaseException,
) -> dict[str, Any]:
    status = recorded["status"]
    detail = recorded.get("detail") or ""
    note = (
        f"the trials finished and were published, but the Modal function then "
        f"died before reporting ({type(exc).__name__}: {exc})"
    )
    delivered = _notify(
        run_id, meta, status=status,
        detail=_scrub_detail(detail if recorded.get("worker_lost") else f"{note}\n{detail}".strip()),
        call_id=str(entry.get("call_id") or ""),
        source=trial_meta.BY_RECONCILER,
    )
    return {"action": "reported", "status": status, "delivered": delivered,
            "from": "status.json"}


def _report_failure(
    run_id: str, entry: dict[str, Any], meta: dict[str, Any], why: str,
    source: str = trial_meta.BY_RECONCILER,
) -> dict[str, Any]:
    # Returned as well, and reconcile logs what is returned.
    why = _scrub_detail(why + "\n" + _recover_work(run_id, meta))
    # Make recovery itself replayable through Re-collect a Finished Job.
    _write_status(Path(JOBS_MOUNT) / run_id, {
        "state": trial_meta.FAILED, "status": trial_meta.FAILED, "run_id": run_id,
        "detail": why, "call_id": str(entry.get("call_id") or ""), "finished_at": _stamp(),
    })
    delivered = _notify(
        run_id, meta, status=trial_meta.FAILED, detail=why,
        call_id=str(entry.get("call_id") or ""), source=source,
    )
    # After the callback, so a slow alert never delays the Fellow.
    _page_outage("trial-runner", meta, "io1 trial runner lost a run", why)
    return {"action": "failed", "why": why, "delivered": delivered}


def _recover_work(run_id: str, notify_meta: dict) -> str:
    """Recover files already collected by Harbor, without restarting any trial.

    Called only on a lost/restarted worker or terminal failure path. Private
    checkpoints are never downloaded by GitHub: copy locally, remove links and
    scrub before deriving rows, then apply the normal publication backstop.
    A checkpoint is partial evidence, never proof of a successful job.
    """
    if not notify_meta.get("modal_app"):
        return "No durable working checkpoint was enabled for this legacy run."
    try:
        job_dir = Path(JOBS_MOUNT) / run_id
        meta = trial_meta.load_meta(job_dir / trial_meta.META_NAME)
        for key in ("run_id", "repo", "head_sha", "pipeline_release", "modal_app"):
            if str(meta.get(key)) != str(notify_meta.get(key)):
                raise ValueError("checkpoint identity mismatch")
        work_volume.reload()
        source = work_checkpoint.work_path(WORK_MOUNT, run_id)
        if not source.is_dir() or source.is_symlink():
            return "No durable working checkpoint was found."
        with tempfile.TemporaryDirectory(prefix="io1-recover-") as directory:
            work = Path(directory) / "work"
            # Preserve links rather than dereferencing them; the scrubber
            # removes them before any result parser sees the snapshot.
            shutil.copytree(source, work, symlinks=True)
            context_path = work / RECOVERY_CONTEXT
            if context_path.is_symlink():
                raise ValueError("linked recovery context")
            context = json.loads(context_path.read_text())
            if (not isinstance(context.get("hidden_model"), str)
                    or not isinstance(context.get("credentials"), list)
                    or not all(isinstance(v, str) for v in context["credentials"])):
                raise ValueError("invalid recovery context")
            context_path.unlink()  # Never part of a publication source.
            held = scrub.Held()
            # Include intermediate calibration-result directories and their
            # parents, before synthesis can follow a link or read a result.
            complete = _backstop(work, meta, [work], held=held, recovery_context=context)
            if complete and not held.kept:
                _synthesize_results(work, meta, 1)
            complete = _backstop(work, meta, held=held, recovery_context=context)
            dropped = _publish(work, job_dir, meta, complete, held, recovery_context=context)
            notice = _withheld_notice(complete=complete, withheld=len(held.withheld()), dropped=dropped)
        return "\n".join(filter(None, [notice,
            "Recovered available checkpoint files; missing or unfinished trials remain unscored."]))
    except Exception as exc:
        _log(f"checkpoint recovery for {run_id} failed: {type(exc).__name__}")
        return "The private checkpoint was retained, but automatic recovery could not publish it."


# --------------------------------------------------------------------------- #
# Trial timelines for a job that has already published
# --------------------------------------------------------------------------- #

@app.function(
    image=IMAGE,
    timeout=TIMELINE_FUNCTION_TIMEOUT_SEC,
    volumes={JOBS_MOUNT: volume},
    secrets=SECRETS,
    cpu=2.0,
    memory=8192,
    # A failure is reported, not retried: a retry would pay for the scoring session again.
    retries=0,
)
def timeline_job(run_id: str) -> dict[str, Any]:
    """Build the trial timelines of a `/run` job that has already published.

    Invoke it with `python tools/trial-runner/timeline_backfill.py RUN_ID`
    (see that file). It reads the job's published trials from `io1-trial-jobs`,
    or from the job's archive when it has been archived, and the tasks from the
    job's bundle; builds the timelines exactly as `run_job` does (the scoring
    document from the cache when this commit already has one, else one session
    per task); and writes `timelines/{job_name}.json`, with
    `timelines/{job_name}/` (a CSV and a `verification/*.verify.json` per
    trial), to the volume:

    * `timeline-index/{run_id}/timelines/` always, with the job's meta.json,
      because an archive is immutable and files added to an archived job's
      directory would fail the archiver's verification;
    * `{run_id}/timelines/` too while the job is still on the working volume.

    Returns `{"run_id", "paths": [volume paths written], "documents":
    {job_name: document}}`. It starts no agent trial and changes no trial,
    reward or analysis. Model calls are the scoring sessions only.
    """
    global _job_started, _job_timeout_sec
    _job_started, _job_timeout_sec = _now(), TIMELINE_FUNCTION_TIMEOUT_SEC
    run_id = job_archive.run_id(str(run_id))
    store = job_archive.Store()
    with tempfile.TemporaryDirectory(prefix="timeline-backfill-") as temp:
        root = Path(temp)
        source = _published_job(run_id, store, root / "job")
        meta = json.loads((source / trial_meta.META_NAME).read_text(encoding="utf-8"))
        if meta.get("kind") != trial_meta.RUN:
            raise ValueError(f"job {run_id} is a {meta.get('kind')!r} job; timelines cover /run jobs only")
        status = json.loads((source / trial_meta.STATUS_NAME).read_text(encoding="utf-8"))
        if (status.get("state") or status.get("status")) not in trial_meta.STATUSES:
            raise RuntimeError(f"job {run_id} has not finished; its own run builds its timelines")
        # That cleanup deletes the job's timeline sandboxes too, this backfill's included.
        if (runs.get(run_id) or {}).get("sandbox_cleanup_pending"):
            raise RuntimeError(f"job {run_id}'s sandbox cleanup is still pending; backfill after it")
        work = root / "work"
        work.mkdir()
        _unpack_tasks(source / trial_meta.BUNDLE_NAME, work, meta.get("tasks") or [])
        labeled = {**meta, "sandbox_kind": TIMELINE_SANDBOX_KIND}
        try:
            built = _build_timelines(work, labeled, source / HARBOR_OUTPUT_DIR / trial_meta.job_name(meta))
        finally:
            if _delete_sandboxes(labeled):
                _log("timeline sandbox cleanup pending; Modal's sandbox timeout bounds the rest")
        out = work / trial_meta.TIMELINES_DIR
        if built is None or not out.is_dir():
            return {"run_id": run_id, "paths": [], "documents": {}}
        held = scrub.Held()
        if not _backstop(work, meta, sources=[out], held=held) or held.kept:
            raise RuntimeError("the backstop could not clean the timelines; nothing was written")
        documents = {path.stem: json.loads(path.read_text(encoding="utf-8"))
                     for path in sorted(out.glob("*.json"))}
        paths = _write_backfill(run_id, out, store, source / trial_meta.META_NAME)
    return {"run_id": run_id, "paths": paths, "documents": documents}


def _published_job(run_id: str, store: Any, destination: Path) -> Path:
    """A local copy of the job's meta, status, bundle and published trials.

    Copied under the job lock, so the archiver cannot move the job mid-read.
    """
    keep = (trial_meta.META_NAME, trial_meta.STATUS_NAME, trial_meta.BUNDLE_NAME, HARBOR_OUTPUT_DIR)
    with store.job_lock(run_id) as acquired:
        if not acquired:
            raise RuntimeError("job archival is in progress; retry the timeline backfill")
        if store.lookup(run_id):
            job_archive.fetch(run_id, destination, store)
            return destination / run_id
        volume.reload()
        active = Path(JOBS_MOUNT) / run_id
        if not (active / trial_meta.META_NAME).is_file():
            raise FileNotFoundError(f"job {run_id} is neither on {trial_meta.VOLUME_NAME} nor archived")
        copy = destination / run_id
        copy.mkdir(parents=True)
        for name in keep:
            path = active / name
            if path.is_symlink() or not path.exists():
                continue
            if path.is_dir():
                shutil.copytree(path, copy / name, symlinks=True)
            else:
                shutil.copy(path, copy / name)
        return copy


def _unpack_tasks(bundle: Path, work: Path, tasks: list[str]) -> None:
    """Extract just the job's task directories from its bundle into *work*."""
    if not bundle.is_file():
        _log("timeline: the job has no bundle; its timelines fall back to X = reward")
        return
    prefixes = tuple(task.strip("/") + "/" for task in tasks)
    with tarfile.open(bundle) as archive:
        members = [member for member in archive.getmembers()
                   if member.name.removeprefix("./").startswith(prefixes)]
        archive.extractall(work, members=members, filter="data")


def _write_backfill(run_id: str, timelines: Path, store: Any, meta_path: Path) -> list[str]:
    """Copy the timeline outputs to the volume; returns the files written.

    The index copy comes first in the result; the job directory gets one too
    while the job has not been archived.
    """
    with store.job_lock(run_id) as acquired:
        if not acquired:
            raise RuntimeError("job archival is in progress; retry the timeline backfill")
        volume.reload()
        written = _index_timelines(run_id, timelines, meta_path)
        if not store.lookup(run_id):
            job = Path(JOBS_MOUNT) / run_id
            if not (job / trial_meta.META_NAME).is_file():
                raise FileNotFoundError(f"job {run_id} left the working volume during the backfill")
            shutil.copytree(timelines, job / trial_meta.TIMELINES_DIR, dirs_exist_ok=True)
            written += sorted(str(Path(run_id) / trial_meta.TIMELINES_DIR / path.relative_to(timelines))
                              for path in timelines.rglob("*") if path.is_file())
        volume.commit()
    _log(f"timeline: wrote {len(written)} file(s) for job {run_id}")
    return written


@app.local_entrypoint()
def status() -> None:
    """Print every tracked job. `modal run tools/trial-runner/app.py::status`."""
    tracked = list(runs.items())
    if not tracked:
        print("no tracked trial jobs")
        return
    for line in _status_lines(dict(tracked), _now()):
        print(line)


def _status_lines(entries: dict[str, Any], now: float) -> list[str]:
    """One line per tracked job; a queued one shows its place and its xAI trials."""
    entries = {run_id: entry for run_id, entry in entries.items() if isinstance(entry, dict)}
    queue = {run_id: n for n, run_id in enumerate(xai_queue.order(entries), 1)}
    lines = []
    for run_id, entry in sorted(entries.items()):
        age = (now - float(entry.get("registered_at") or now)) / 3600
        place = (f" queue={queue[run_id]}/{len(queue)} xai={entry['xai_trials']}"
                 if run_id in queue else "")
        lines.append(
            f"{run_id:>14}  {entry.get('kind', '?'):<5} "
            f"{entry.get('status', 'unknown'):<11} "
            f"reported={bool(entry.get('reported'))} "
            f"age={age:.1f}h call={entry.get('call_id') or '-'}{place}"
        )
    return lines


@app.function(image=IMAGE, secrets=SECRETS, timeout=660)
def cleanup_workflow_sandboxes(provider: str, repo: str) -> int:
    """Sweep Actions-owned sandboxes with existing Modal-held provider credentials."""
    if provider not in {"modal", "daytona"}:
        raise ValueError("unknown provider")
    if repo != "anthology-research/inference-optimization-1":
        raise ValueError("repository is not allowed for workflow cleanup")
    env = dict(os.environ, GITHUB_REPOSITORY=repo, GH_TOKEN=_installation_token(repo))
    with tempfile.TemporaryDirectory(prefix="workflow-cleanup-") as directory:
        return _stream(
            [sys.executable, str(Path(__file__).with_name("workflow_cleanup.py")), provider],
            cwd=Path(directory), env=env, log=Path(directory) / "cleanup.log",
            timeout_sec=540, cleanup_sec=5,
        )


# --------------------------------------------------------------------------- #
# /peek: read a PR's live trials without touching them
# --------------------------------------------------------------------------- #

PEEK_REPOSITORIES = frozenset({"anthology-research/inference-optimization-1"})
PEEK_TIMEOUT_SEC = 15 * 60
# At most one scoring session per task (none when the commit's document is
# cached), then code over every live trial (see peek_timeline).
PEEK_TIMELINE_TIMEOUT_SEC = 60 * 60
# Labels the scoring session's own sandboxes, so the original job's cleanup
# never deletes them, peek never lists them as trials, and their cleanup
# deletes nothing else.
PEEK_TIMELINE_SANDBOX_KIND = "peek-timeline"


def _peek_meta(run_id: str) -> dict[str, Any] | None:
    """The live job's meta, read from the jobs volume."""
    try:
        return trial_meta.load_meta(Path(JOBS_MOUNT) / job_archive.run_id(run_id) / trial_meta.META_NAME)
    except Exception:
        return None


def _peek_trial_config(run_id: str, meta: dict | None, trial: str) -> dict | None:
    """Harbor's trial config.json, written when the trial started and
    checkpointed with the job's private work directory."""
    if not meta or not trial or "/" in trial or trial.startswith("."):
        return None
    path = (work_checkpoint.work_path(WORK_MOUNT, job_archive.run_id(run_id)) / HARBOR_OUTPUT_DIR
            / trial_meta.job_name(meta) / trial / "config.json")
    if path.is_symlink() or not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _peek_redaction_context(run_ids: set[str]) -> dict[str, Any]:
    """What the backstop removes from a peek: this container's credentials,
    the hidden model ID, and each live job's minted relay tokens, which only
    that job's private recovery context records."""
    credentials: set[str] = set()
    hidden = _hidden_model()
    for run_id in sorted(r for r in run_ids if r):
        try:
            path = work_checkpoint.work_path(WORK_MOUNT, job_archive.run_id(run_id)) / RECOVERY_CONTEXT
            if path.is_symlink() or not path.is_file():
                continue
            context = json.loads(path.read_text())
        except Exception:
            continue
        values = context.get("credentials")
        if isinstance(values, list):
            credentials.update(v for v in values if isinstance(v, str))
        if not hidden and isinstance(context.get("hidden_model"), str):
            hidden = context["hidden_model"]
    return {"hidden_model": hidden, "credentials": sorted(credentials)}


@app.function(
    image=IMAGE,
    secrets=SECRETS,
    volumes={JOBS_MOUNT: volume, WORK_MOUNT: work_volume},
    timeout=PEEK_TIMEOUT_SEC,
    cpu=2.0,
    memory=8192,
    retries=0,
)
def peek_sandboxes(repo: str, pr_number: str, chart: bool = True) -> dict[str, Any]:
    """Snapshot the PR's live agent trials on Modal and Daytona (peek.py).

    Read-only: lists sandboxes by their labels and copies their logs. The
    copy passes the hidden-model and credential backstop, with the live jobs'
    relay tokens, and the spot rewrite, before anything leaves this function.
    With *chart*, it starts `peek_timeline` on the converted trajectories and
    returns that call's id; the Rollout Peek workflow waits for it separately,
    so the table never waits on the chart.
    """
    if repo not in PEEK_REPOSITORIES:
        raise ValueError("repository is not allowed for peek")
    expected = peek.labels(repo, pr_number)
    taken = _stamp()
    volume.reload()
    work_volume.reload()
    with tempfile.TemporaryDirectory(prefix="peek-") as temp:
        root = Path(temp)
        out = root / "peek"
        out.mkdir()
        live, notes = peek.list_live(expected, log=_log)
        used: set[str] = set()
        rows = [peek.snapshot(item, out, used, meta_for=_peek_meta, config_for=_peek_trial_config, log=_log)
                for item in live]
        for row in rows:
            row["note"] = spot_gpus.neutral_detail(row["note"]) if row["note"] else ""
        trials = peek.live_trials(out, rows)
        peek.write_index(out, pr=str(pr_number), taken_at=taken, rows=rows, notes=notes)
        held = scrub.Held()
        context = _peek_redaction_context({row["run_id"] for row in rows})
        complete = _backstop(root, {}, sources=[out], held=held, recovery_context=context)
        if complete:
            spot_gpus.hide_spot_tree(out)
        if not complete or held.kept:
            _log("peek: the backstop could not clean the snapshot; nothing is returned")
            return {"schema": 1, "taken_at": taken, "complete": False, "archive": b"",
                    "withheld": len(held.withheld()), "timeline_call_id": ""}
        call_id = ""
        payload = []
        for trial in trials:
            trial_dir = Path(trial["trial_dir"])
            path = trial_dir / peek.TRAJECTORY
            if not path.is_file():
                continue  # withheld by the backstop
            config = trial_dir / "config.json"
            payload.append({
                **{k: trial.get(k) for k in ("trial", "run_id", "kind", "task", "agent", "model",
                                              "head_sha", "trial_stage")},
                "trajectory": json.loads(path.read_text(encoding="utf-8")),
                "config": json.loads(config.read_text(encoding="utf-8")) if config.is_file() else None,
            })
        if chart and payload:
            call_id = peek_timeline.spawn(repo=repo, pr_number=str(pr_number), snapshot_at=taken,
                                          trials=payload).object_id
        return {"schema": 1, "taken_at": taken, "complete": True, "archive": peek.archive(out),
                "withheld": len(held.withheld()), "timeline_call_id": call_id}


def _peek_tasks(run_id: str, tasks: set[str], dest: Path) -> None:
    """Copy the live job's task directories (unpacked from its bundle when the
    job started) out of its private work directory."""
    source = work_checkpoint.work_path(WORK_MOUNT, job_archive.run_id(run_id))
    meta = _peek_meta(run_id) or {}
    for task in meta.get("tasks") or []:
        slug = str(task).rstrip("/").rsplit("/", 1)[-1]
        if slug not in tasks or ".." in Path(task).parts:
            continue
        path = source / task
        if path.is_dir() and not path.is_symlink():
            shutil.copytree(path, dest / task, symlinks=True)


def _peek_cleanup(repo: str, run_id: str) -> None:
    """Delete the scoring session's sandboxes; never touches the trial's own."""
    for provider in ("modal", "daytona"):
        try:
            with tempfile.TemporaryDirectory(prefix="peek-cleanup-") as directory:
                _stream([sys.executable, str(Path(__file__).with_name("sandbox_cleanup.py")),
                         repo, run_id, PEEK_TIMELINE_SANDBOX_KIND, provider],
                        cwd=Path(directory), env=dict(os.environ),
                        log=Path(directory) / "cleanup.log", timeout_sec=60, cleanup_sec=5)
        except Exception as exc:
            _log(f"peek timeline {provider} cleanup pending: {type(exc).__name__}")


@app.function(
    image=IMAGE,
    secrets=SECRETS,
    volumes={JOBS_MOUNT: volume, WORK_MOUNT: work_volume},
    timeout=PEEK_TIMELINE_TIMEOUT_SEC,
    cpu=2.0,
    memory=8192,
    retries=0,
)
def peek_timeline(repo: str, pr_number: str, snapshot_at: str, trials: list[dict]) -> dict[str, Any]:
    """The mid-run chart's data: one live job document (kind "peek") per run.

    Reads each live trial's val.sh results by code, with the task's scoring
    document from the cache or one scoring session (`timeline.pipeline.build_peek`).
    Returns `{"documents": [...], "errors": [...]}`; a run whose build fails
    is an error line, never an exception, so other runs still chart.
    """
    if repo not in PEEK_REPOSITORIES:
        raise ValueError("repository is not allowed for peek")
    global _job_started, _job_timeout_sec
    _job_started, _job_timeout_sec = _now(), PEEK_TIMELINE_TIMEOUT_SEC
    work_volume.reload()
    volume.reload()
    documents, errors = [], []
    with tempfile.TemporaryDirectory(prefix="peek-timeline-") as temp:
        for run_id, group in peek.group_by_run(trials).items():
            work = Path(temp) / run_id
            meta = _peek_meta(run_id) or {}
            labeled = {**meta, "repo": repo, "run_id": run_id, "pr_number": str(pr_number),
                       "kind": meta.get("kind") or trial_meta.RUN,
                       "sandbox_kind": PEEK_TIMELINE_SANDBOX_KIND}
            try:
                work.mkdir(parents=True)
                _peek_tasks(run_id, {t["task"] for t in group}, work)
                trial_dirs = peek.write_trial_dirs(work / "live", group)
                path = timeline_pipeline.build_peek(
                    trial_dirs=trial_dirs, task_root=work, out_dir=work / "timelines",
                    scratch=work / "timeline-tasks", run_id=run_id,
                    job_name=f"peek-pr{pr_number}-{run_id}", head_sha=meta.get("head_sha") or "",
                    snapshot_at=snapshot_at,
                    run_harbor=lambda dataset, job_name, log, w=work, m=labeled: _timeline_harbor(
                        w, m, dataset, job_name, log),
                    log=_log, scoring_cache=_scoring_cache())
                _commit_scoring_cache()
                if path is None:
                    errors.append(f"run {run_id}: no timeline was written")
                    continue
                held = scrub.Held()
                if not _backstop(work, meta, sources=[path], held=held) or held.kept or not path.is_file():
                    errors.append(f"run {run_id}: the timeline could not be cleaned")
                    continue
                documents.append(json.loads(path.read_text(encoding="utf-8")))
            except Exception as exc:
                _log(f"peek timeline for {run_id} failed: {type(exc).__name__}")
                errors.append(f"run {run_id}: {type(exc).__name__}")
            finally:
                _peek_cleanup(repo, run_id)
    return {"documents": documents, "errors": errors}

