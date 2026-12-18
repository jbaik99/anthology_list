# Process-local UVM admission guard

This is an adaptation of Kartik's guard in [Anthology PR #165](https://github.com/anthology-research/inference-optimization-1/pull/165), branch `kartik/vptq-small-batch-linear`, read on 2026-10-28. It is task infrastructure, not a candidate optimization. The guard files retain the original source blob IDs; TASK-192 renames the symbol prefix and MPS exclusion path. `UPSTREAM_AUDIT.md` preserves the upstream audit with its limits.

| Upstream file | Git blob |
|---|---|
| guard.cc | 8090c373384ef30bdb96c39c32e574f1a54ef261 |
| guard.h | 63d36e72aacfc1b3f369952d8469fa96830e364c |
| driver_adapter.h | eb3dd0fea10ebe11a07300918bbb5a58fbb54598 |

TASK-192 adds a small bootstrap, a late-loaded worker library and independent process-level GPU access probes. No Lupine client/server implementation is included.

## Boundary

The bootstrap has no CUDA dependency. Before loading the trusted worker library it checks the exact loaded NVIDIA/UVM module identities, excludes inherited NVIDIA handles and MPS, and installs a seccomp filter. Every UVM initialize call must use its trusted syscall site, which applies the audited access-disable flag and verifies the per-FD pageable-access query. Unknown flags or versions fail closed. Native Linux x86_64 is the admitted execution architecture.

The worker creates its context, rejects host-page-table access (ATS), and verifies the guarded UVM receipts again before loading submitted modules. Device attribute 88 alone is no longer treated as the effective per-process permission. Newly initialized UVM handles remain mediated. This is not a host-wide driver change.

Ordinary worker stack, heap and mmap memory holds command state; none is registered with CUDA. Only destination buffers are explicitly host-mapped. Pristine source/reference copies and accepted clocks remain in the separate root CPU supervisor, which never initializes CUDA. The candidate consists only of device code, compiled under UID 2000; no candidate host library is loaded.

Before any submission is executed, fresh workers must pass mapped-memory write/read, six negative access probes (stack/heap/mmap, read/write), then mapped-memory write/read again. Each negative probe must return CUDA_ERROR_ILLEGAL_ADDRESS without changing its host canary. Each poisoned context is discarded with its process. This is a required hardware admission test, not evidence already obtained locally.

## Primary-source cross-check

NVIDIA's exact source revisions are recorded in `driver_adapter.h`. This implementation review checked the flag definitions and access predicates in `uvm_types.h`, `uvm_hmm.c` and `uvm_va_space.c` at each of the seven listed open-module revisions.

For 595.91.07, [uvm_hmm.c](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/9f087a6d4e86d85acc0ce1d354d6276fe5047b29/kernel-open/nvidia-uvm/uvm_hmm.c) tests the disable-HMM bit in the individual VA space. The initializer and per-FD query are in `uvm.c`; command/structure definitions are in `uvm_linux_ioctl.h` and `uvm_ioctl.h`. Flag 1 and mask 3 apply to the admitted 580/595 versions.

For 610.43.02/610.57.04, [uvm_va_space.c](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/57130a2702d565be81200ea2e114abcb0455e8bb/kernel-open/nvidia-uvm/uvm_va_space.c) refuses pageable access using flag 4 and mask 7. Flag 1 only prevents migration and is not an access boundary. These different semantics are retained.

Admission of proprietary 580.159.03 relies on the upstream extracted-package audit, not a new independent package audit. Version/srcversion/build-note stability is recorded; it does not cryptographically attest the running driver binary. The NVIDIA driver, OS and compiler remain trusted.

## Failure reporting and qualification

Admission probes run before any submitted kernel. An unknown driver or
unestablished access boundary stops execution. Failures after admission are not
reclassified as unsupported-host admission. Platform diagnostic and official
evaluation records are tracked separately in the author qualification notes.

Local Python tests cover sequencing, mirror consistency and report/error classification. Native x86_64 compilation, seccomp execution and the GPU probes are distinct checks and must be recorded separately. No old successful probe qualifies this new worker or establishes its performance.
