# Native supervisor transport repair

This change follows baseline 41404726066 on 41001af28. Five evaluations
completed; test 1 stopped in the first trusted identity control. Its 192
pairs contained 71 and 77 calls above the existing second-mode threshold.
The collection remains failed. No candidate kernel ran in that control.

## Implementation

Only the supervisor's armed pipe exchange moves from Python retry loops to
a CPU-only native helper. The existing Python monotonic wall clock still
starts before request release and stops after the complete response. It
includes the native call, all scheduling delays and final CUDA completion.
CPU usage and context switches are diagnostic observations; neither is
subtracted from elapsed time or used to accept, reject or select samples.

The helper is installed under /opt/hicache and loaded only in the separate
non-CUDA supervisor. The CUDA worker, its UVM guard, immutable modules,
final context barrier and every-call reset/full oracle comparison are
unchanged. Absolute per-call/global deadlines still apply to stalled or
partial pipe exchanges. Both evaluation images use identical helper sources.
Protocol v10 binds the helper and prevents mixing earlier protocol results.

The CUDA reference remains the previously measured cooperative SM-output
implementation. The strong starter, all 24 equal-weight cases, all 15 large
cases, sample counts, estimator, target and stability limits are unchanged.
The real failed control is retained as a regression and must still fail.

## Review disposition

| Review concern | Response and evidence boundary |
|---|---|
| Human identity-noise Major 4416472708 | Keep independent wake, equal preparation, balanced orders and order-specific Q25. Reduce Python intervention inside armed I/O; retain every delay in the authoritative wall time. |
| Hosted baseline completion | Native I/O is bounded and tested with real pipes, truncated responses and stalled workers. The hosted failure is not attributed to CPU or GPU from latency alone; new GPU outcomes are not claimed. |
| Human headroom Major 4416472713; QA 6561107021 finding 2 | Preserve the actual optimized reference and the original matrix. The earlier valid reference measurements and narrow headroom remain in REFERENCE_RESULTS.md. No new reference-versus-vector separation or target attainment is claimed. Proposal Section 03's human-review route remains the disposition for the residual task-suitability question. |
| Candidate-specific host variation; QA finding 1 | Preserve the old valid regressing result and current coverage limitations. No candidate-speed admission, host-class filtering or result exclusion is added. Baseline identity is not presented as candidate consistency. |
| Reward feedback Minor; QA finding 3 | Preserve the equivalent numeric output contract and existing guide/precedent justification in AUTHOR_NOTES.md. This transport change does not alter reward mapping or claim reviewer acceptance of that justification. |
| Gen4/Gen5 mismatch; QA finding 4 | Preserve Gen5 x16/UVM admission in both full evaluators and filesystem-only startup. No guarantee of platform host replacement is added. |

After approved publication, the required path remains successful push checks,
one authorized baseline collection with six normal outcomes, then current QA
and a response to each finding before requesting human Check-in. Additional
GPU commands, PR prose changes and platform submission need user authorization.

## Engineering references

- CPython ctypes CDLL releases the GIL while native functions run:
  https://docs.python.org/3/library/ctypes.html#ctypes.CDLL
- pyperf documents CPU pinning/isolation and context-switch diagnostics:
  https://pyperf.readthedocs.io/en/latest/system.html
- Anthology requires equivalent validation/verifier behavior and explicit
  infrastructure failures without fabricated reward:
  https://github.com/anthology-research/inference-optimization-1/blob/main/docs/contributor-guide/implementation-guide.md

These references motivate the transport and diagnostics; they do not prove
removal of this hosted node's latency modes or a GPU performance improvement.
