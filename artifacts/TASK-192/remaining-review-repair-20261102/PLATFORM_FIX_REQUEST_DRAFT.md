WITHHELD: the user objected to posting this request. Do not publish. An allocation-path repair candidate is prepared in ../host-path-repair-20261102/. This draft is retained only as history.

Request for TASK-192 / PR #297: a supported pre-agent hardware-admission and fresh-sandbox path.

The v12 baseline now has six valid results ([41498073106](https://github.com/anthology-research/inference-optimization-1/actions/runs/41498073106)), with mean rewards 0.0089815 in validation and 0.0030941 in the verifier. The remaining host-consistency repair needs the development and clean-verifier environments to receive the same declared, available H100 host profile, including Gen5 x16 and the relevant driver/virtualization/NUMA class.

Two concrete integration facts prevent implementing that entirely in the task package:

- The deployed [environment option allowlist](https://github.com/anthology-research/inference-optimization-1/blob/526d0e871b5cb2d2e35612f71123754c50f134ef/tools/trial-runner/environment_kwargs.py) forwards only `modal_vm_runtime=false` or its omission. There is no task-level host selector. The [provider override](https://github.com/anthology-research/inference-optimization-1/blob/526d0e871b5cb2d2e35612f71123754c50f134ef/tools/trial-runner/task_policy.py) is trusted runner configuration; choosing a provider alone does not establish a hardware profile.
- Collection 41347146352's healthcheck failed three times within one sandbox and then recorded `Exception HealthcheckError is not in include_exceptions, not retrying`. The current successful baseline's saved job config still includes `EnvironmentUnsupportedError` in fresh-trial retry handling and excludes `HealthcheckError`. Reintroducing the same healthcheck would repeat that failure route.

Please identify or enable the supported setup-time route that classifies a **hardware incompatibility before the agent starts** as `EnvironmentUnsupportedError`, with the existing bounded fresh-sandbox retries. Also confirm an available execution profile that can be delivered to both phases. A missing/broken task installation should remain a package error, distinct from incompatible hardware.

The task can then enforce that declared profile before submitted modules or agent work run. Eligibility must be declared before results are observed; completed valid scores, including the old VM regression, remain in the record. The original 24 equal weights, fifteen large cases, strong baseline and full oracle protections stay intact.

This request is for execution-policy configuration needed to implement the host repair. It does not request Check-in approval, a waiver of host consistency, a task rescope or a paid GPU dispatch.
