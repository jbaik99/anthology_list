# TASK-192 review response under the existing scope

Base PR head: 8817daae248d5c66f42508ff8650ce6d1317ce1e.
This document describes an unapplied author patch, not a QA approval.

## Source performance change

The current non-bulk fill/drain pair has private producer/consumer ownership.
The new private_rows.cuh preserves its tile schedule, source-pointer reuse,
page mapping caches and coalesced host stores, while holding each lane's values
privately. It preloads the following tile before draining the current tile.
The implementation covers 21 original cases, including 12 large cases.
The three D=2048 cases retain the existing bulk kernel and its barriers.
The single fixed profile is unchanged; there is no measurement/profile switch.
The new public-width plan still includes every proposal case in performance.

Compiled properties: new entry 121 registers, 0 shared bytes, 0 stack/spills,
26,624 bytes of machine code. The prior cooperative entry is 56 registers,
32,784 shared bytes and 47,872 code bytes. Its machine-code hash and the starter
hash are unchanged. The increased register demand is a material risk. Removed
shared-memory operations and shorter code are mechanisms, not GPU speedups.
This is an implemented optimization candidate, not evidence that the headroom
finding is closed. It also does not establish a gap beyond simple vectorization.

## Measurement change and its precise limit

The existing baseline failure is retained. Test 1 has 37/192 delayed calls in
one slot at the same geometry where Test 3 has 42/192 in both slots. Test 3's
trusted identity ratio is 0.9997459471 while latency has distinct ~0.35ms and
~3.2ms populations. The slow-mode refusal is warranted by those observations.

The diagnostic patch records trusted supervisor thread CPU use/context
switches and worker scheduler counters outside the authoritative wall-clock
interval. The worker scheduler window is explicitly broader: it includes
ARM/wake and the timed call. It cannot by itself attribute delay to the GPU
kernel or separate every CUDA driver subphase. Missing counters are recorded
as unavailable; they never cause setup/admission failure.

Every observation is retained in each checked invocation. No diagnostic can
change the speedup, reward, order, sample count, thresholds, refusal, host
admission or retry policy. The supervisor still owns the only score clock.
No GPU event or worker-provided timing replaces it. Both runtimes are identical.
The protocol receipt is versioned and hashes the helper, so old and new source
measurements cannot be silently combined. This is root-cause instrumentation;
it does not remove the observed stalls and does not close the stability Major.

## Other review and proposal obligations

- Keep 24 equally weighted cases and 15 large cases; no baseline fallback in
  those cases, no destination/oracle shortcut and no removed output check.
- Keep the strong starter's exact machine code, fresh non-answer preparation,
  full byte/source/mapping/guard checks, no-copy/already-present negatives,
  supervisor/oracle process boundary, module restrictions and UVM guard.
- Keep 1% per-control and 0.3% aggregate identity bounds and the 1.5x/20%
  second-mode rule. No post-test unsupported marker or favorable retry.
- Keep startup file checks and symmetric pre-test Gen5/UVM admission. This
  does not promise that the platform replaces an agent host before a session.
- Keep instruction.md, the target and reward mapping unchanged. The readable
  reward-mapping minor retains its existing documented contract justification;
  this patch does not claim a reviewer has accepted it.
- The baseline requires six normal results. /review and a human Check-in
  cannot replace that missing result. Current QA is still on d91561e.
- No /reference, profile switch, Probe ZIP, extra GPU comparison, hosted retry,
  PR body edit, commit/push or platform status change is performed here.

## Engineering references

NVIDIA CUDA 12.8 Best Practices, register pressure and occupancy:
https://docs.nvidia.com/cuda/archive/12.8.0/cuda-c-best-practices-guide/index.html#register-pressure

Python resource usage counters (CPU accounting, not a device timer):
https://docs.python.org/3.12/library/resource.html#resource.getrusage

Latest task design criteria (multiple optimization levers, no anchor fitting):
https://github.com/anthology-research/inference-optimization-1/blob/main/docs/contributor-guide/task-design.md

Latest task lifecycle:
https://github.com/anthology-research/inference-optimization-1/blob/main/docs/contributor-guide/task-lifecycle.md
