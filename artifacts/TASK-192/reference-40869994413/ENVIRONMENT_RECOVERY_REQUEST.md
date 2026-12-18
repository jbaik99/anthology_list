TASK-192 / PR #297 / reference request 40859881427, collection 40869994413
Head: 352241a1a593121de2b970dc6eab18a47a4d9dff

Trial 1 stopped before any workload with EnvironmentUnsupportedError. The host
reported proprietary NVIDIA 610.43.02 (banner: NVIDIA UNIX x86_64 Kernel Module),
while our version-specific HMM isolation adapter currently audits the open
610.43.02 module, not that proprietary module. Its guard refused admission at
module-family verification, before device-code execution. The reference packager
itself exited successfully. Trials 2 and 3 completed both splits with invalid=0.

Please advise whether the failed trial can be recovered on an audited supported
host while retaining the completed trial 2/3 results, rather than repeating all
three trials. Tested compatible driver families in those completed trials were
595.91.07 and 595.71.05. This is a request to recover missing environment results,
not to discard low scores or to bypass the memory-isolation checks.

Completed primary speedups: trial 2 validation 1.0595524209, test 1.0468929226;
trial 3 validation 1.0632679940, test 1.0610504600. Trial 2 test reward is
0.9378584528 and must be retained as reported. Large-transfer regressions are
also retained; recovering the missing environment does not resolve them.

Result: https://github.com/anthology-research/inference-optimization-1/pull/297#issuecomment-6494558479
Artifacts: https://github.com/anthology-research/inference-optimization-1/actions/runs/40869994413/artifacts/12896155379
This draft has not been posted or sent.
