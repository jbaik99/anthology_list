### Static Checks

**26 controls:** 25 passed · 0 failed · 1 warning · 0 not applicable

Each control links to its checker file.

<details>
<summary><b>1 warning</b> ⚠️</summary>

| Control | Details |
|---|---|
| [Eval tell scan](checks/static/controls/eval-tell-scan/check.py#L1) | Review: <code>environment/trusted/result_writer.py: may tell the agent it is being evaluated: &#x27;reward&#x27; (line 16); reword it as a real user would, or explain the need to the reviewer</code> (+2 more) ([Full diagnostics](#static-diagnostic-8)). Review whether the wording reveals hidden evaluation details or belongs in the task context. |

</details>

<details>
<summary><b>25 passed</b> ✅</summary>

| Control | Details |
|---|---|
| [Agent Dockerfile references](checks/static/controls/agent-image-isolation/check.py#L1) | Local COPY and ADD sources in the agent Dockerfile use allowed paths. No forbidden paths, variable-based sources, or unverifiable parent traversal were found. |
| [CPU-count command usage](checks/static/controls/nproc/check.py#L1) | No nproc CPU-count calls were found in the scanned Dockerfiles and shell scripts. |
| [Canonical workspace paths](checks/static/controls/canonical-workspace-paths/check.py#L1) | The agent Dockerfile’s final WORKDIR is /workspace. Instructions and the baseline, solver, validation, and test scripts contain no /app references. |
| [Compose host-bind safety](checks/static/controls/compose-host-binds/check.sh#L1) | No forbidden host bind mounts were detected in the Compose files under environment/. |
| [Conditional pytest versions](checks/static/controls/pytest-version/check.sh#L1) | Check passed. |
| [Dependency pinning](checks/static/controls/pip-pinning/check.py#L1) | No unpinned packages were found in the install commands this check scans, apart from allowed exceptions. |
| [Dockerfile sanity](checks/static/controls/dockerfile-sanity/check.sh#L1) | No version-pinned apt packages or missing apt update and cleanup steps were detected. |
| [GPU type validation](checks/static/controls/gpu-types/check.py#L1) | Agent and verifier environments both request H100 GPUs with gpu_types = [&quot;H100!&quot;]. |
| [Harbor environment options](checks/static/controls/environment-kwargs/check.py#L1) | VM runtime is disabled or omitted, as required for GPU tasks. No unsupported or misplaced environment options were found. |
| [Instruction session time limits](checks/static/controls/instruction-time-limit/check.py#L1) | instruction.md contains no agent session time limits or countdown instructions. |
| [Metadata schema](checks/static/controls/metadata-schema/check.py#L1) | task.toml meets schema 1.4 requirements for task details, metrics, reward, and baseline summaries. No forbidden fields or reserved calibration overrides were found. |
| [Network policy](checks/static/controls/network-policy/check.py#L1) | Setup allows exactly x.ai and storage.googleapis.com; the agent uses no-network with no allowed hosts. Verifier network mode is no-network or omitted. |
| [No canary markers](checks/static/controls/no-canary/check.sh#L1) | No banned canary phrases were found in the package’s text files. |
| [No extra agent tools](checks/static/controls/extra-tools-manifest/check.py#L1) | metadata.extra_tools and environment.mcp_servers are omitted or empty arrays. |
| [No instruction anti-cheat boilerplate](checks/static/controls/instruction-no-cheat/check.py#L1) | instruction.md contains no &quot;do not cheat&quot; boilerplate. |
| [Required package layout](checks/static/controls/required-package-layout/check.py#L1) | All required files and folders are present, non-empty where required, and have the required permissions. The package contains no timer.sh files, other disallowed entries, or files over 100 MiB, and the agent Dockerfile copies workspace/ to /workspace/. |
| [Runner variable templates](checks/static/controls/runner-env-templates/check.py#L1) | Check passed. |
| [Submission contract](checks/static/controls/submission-contract/check.py#L1) | task.toml declares exactly artifacts = [&quot;/workspace/submission&quot;] at the top level, and instruction.md mentions /workspace/submission. |
| [Task resource limits](checks/static/controls/resource-limits/check.py#L1) | Agent and verifier resource settings are valid and within the caps: 1 GPU, 16 CPUs, 192 GiB RAM, and 100 GiB disk. |
| [Task slug and package name](checks/static/controls/task-identity/check.py#L1) | The task folder uses lowercase kebab-case and is at most 64 characters long. task.name matches inference-optimization-1/hicache-page-writeback. |
| [Timeout limits](checks/static/controls/compute-budget/check.py#L1) | Agent and verifier build timeouts and execution timeouts are finite and positive, with the agent set to exactly 12 hours and verifier capped at 2 hours. Agent and verifier GPU counts are both 1. |
| [Validation and test contract](checks/static/controls/validation-test-contract/check.py#L1) | Both val.sh and test.sh reference /logs/verifier/reward.json and include quoted keys for reward, invalid, and every declared metric. Neither references /logs/verifier/reward.txt. |
| [Verifier environment](checks/static/controls/verifier-environment/check.py#L1) | The verifier uses separate mode with top-level artifact declarations and a tests/Dockerfile. The Dockerfile copies tests into /tests and explicitly creates the artifact parent directories. |
| [Verifier runtime test-tool installs](checks/static/controls/verifier-tooling-baked/check.py#L1) | No explicit installs of pytest or pytest-json-ctrf were found in tests/test.sh. |
| [Verifier submission user](checks/static/controls/submission-execution-user/check.py#L1) | metadata.execution.submission_uid specifies a non-root numeric UID, and the verifier image declares a matching account. |

</details>

### Full diagnostics

<a id="static-diagnostic-8"></a>
**Eval tell scan — /home/ubuntu/anthology/artifacts/TASK-192/measurement-research-20261101/proposed-v3/tasks/hicache-page-writeback**

<pre>WARNING /home/ubuntu/anthology/artifacts/TASK-192/measurement-research-20261101/proposed-v3/tasks/hicache-page-writeback/environment/trusted/result_writer.py: may tell the agent it is being evaluated: &#x27;reward&#x27; (line 16); reword it as a real user would, or explain the need to the reviewer
WARNING /home/ubuntu/anthology/artifacts/TASK-192/measurement-research-20261101/proposed-v3/tasks/hicache-page-writeback/environment/workspace/runtime/CONTRACT.md: may tell the agent it is being evaluated: &#x27;reward&#x27; (line 175); reword it as a real user would, or explain the need to the reviewer
WARNING /home/ubuntu/anthology/artifacts/TASK-192/measurement-research-20261101/proposed-v3/tasks/hicache-page-writeback/environment/workspace/runtime/evaluate.py: may tell the agent it is being evaluated: &#x27;reward&#x27; (line 494); reword it as a real user would, or explain the need to the reviewer</pre>
