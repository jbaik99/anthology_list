# Startup admission repair — review package

The retained 07b45221b logs distinguish two paths: a verifier's
environment_unsupported.json produced EnvironmentUnsupportedError and a fresh
attempt, while a startup HealthcheckError ended the trial without replacement.
This package supplies code for the latter path rather than requesting a waiver.

## Two dependent changes

1. runner-healthcheck-retry.patch changes the trusted runner's retry allowlist
   and its tests. It adds HealthcheckError to the existing three-retry budget.
   Permanent healthcheck errors still fail after four attempts. Wrong answers,
   agent timeouts and missing rewards are not added to the allowlist. The
   existing test module gains two cases for Harbor's real retry queue.
2. task-startup-admission.patch performs the same strict Gen5/UVM admission
   before the agent starts. It allows 90 seconds inside a 120-second healthcheck
   and uses one check per sandbox. The remaining bounded retries belong to the
   runner and create fresh attempts. It also contains the four-file confirmed
   metadata/documentation correction prepared earlier.

The runner change must be reviewed and deployed before enabling the task's new
startup check. Applying the task patch alone repeats the observed startup-fail
path. These are separate patches: trusted runner code is outside TASK-192's
package. Neither patch has been applied to production, committed, pushed or
deployed.

## Evidence and limits

- Task admission CPU checks: 19 passed.
- Actual runner module's FlagsTest and BackoffTest: 4 passed through the
  dependency-free check_retry_policy_cpu.py harness.
- Static checks: 25 passed, one existing reward-wording warning.
- Both patches pass git apply --check --whitespace=error-all.
- The private pinned Harbor dependency is unavailable locally. The prepared
  HarborRetryLoopTest cases and a real fresh-host smoke test were not run.
- Host-consistency performance Major and headroom Major remain separate from
  this startup repair. This package does not prove either Major closed.
- Existing GPU performance sources, allocator, estimator, settings and stability
  thresholds are unchanged. The speculative allocation and Gen4-quick changes
  from the 22-file patch are not included.
- Documentation comments change package/source receipts. Earlier official
  results retain their original identity and are not relabelled as new runs.

No external request, PR comment, new PR, GPU run or platform submission was made.
