Subject: TASK-192 — hosted H100 HMM compatibility and preflight failure handling

Hi Anthology team,

I'm implementing the approved TASK-192 (hicache-page-writeback) and need to
confirm a supported execution environment before spending more probe time.

The technical reviewer highlighted HMM access to a CUDA worker's pageable host
memory. The current draft uses a separate CPU supervisor and a non-root CUDA
worker, and fails closed before executing kernels if pageable-memory access is
enabled. It does not claim that process separation alone protects the worker's
own host control state on HMM-enabled nodes.

Our hosted probes received different H100 configurations:

- Probe 225e8d47: NVIDIA driver 580.159.03, PAGEABLE_MEMORY_ACCESS=0,
  PAGEABLE_MEMORY_ACCESS_USES_HOST_PAGE_TABLES=0. All nine smoke checks passed,
  including no-copy/stale-answer negative controls.
- Probe 8158ea1b: the same reported capability values. Five timing experiments
  completed; our diagnostic deadline prevented the final experiment. We made a
  focused continuation instead of repeating the completed work.
- Probe 26ca10c0-b3c2-4215-af30-e4a72c31c76c: NVIDIA driver 595.91.07,
  PAGEABLE_MEMORY_ACCESS=1, PAGEABLE_MEMORY_ACCESS_USES_HOST_PAGE_TABLES=0.
  Image setup and CUDA compilation succeeded, but the worker rejected this
  environment before any warm-up or measured kernel call. The reported error is
  "HMM/ATS pageable access is enabled; isolation is not qualified on this node".

Could you confirm:

1. Is a supported hosted H100 configuration with pageable-memory access disabled
   available or selectable for this task? I understand that driver pinning is not
   supported; the requirement is the actual capability state, not a particular
   driver number. If not, we need to resolve the HMM-compatible execution boundary
   with the reviewer before proceeding.
2. Does the new environment_unsupported.json handling apply to platform Baseline
   probes with verification disabled, or only to the official evaluation paths?
   Where should a probe report this pre-test incompatibility, and does it trigger
   a fresh-sandbox retry?

We will retain the capability gate and will not treat these pre-test environment
failures as invalid submissions or zero-reward performance results. I can provide
the complete Harbor job archive for probe 26ca10c0, including the worker and
timing-report logs.

Thank you.
