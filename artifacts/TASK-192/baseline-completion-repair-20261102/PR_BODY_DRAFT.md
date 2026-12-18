## Task

Optimize complete GPU-to-host KV-cache page write-back with layout conversion
and bit-exact output. The submission is CUDA device source plus a declarative
direct/staged execution plan. The original eight proposal geometries and three
mapping modes remain 24 equally weighted cases, including all fifteen large
128 MiB–1 GiB cases.

## Why it matters for AI research

KV-cache write-back makes GPU capacity available while preserving cached
attention data. This task isolates indexed transfer and rearrangement from
per-layer GPU tensors into a token-first host pool, without model weights or
a serving stack.

## What makes it hard

The implementation must balance input access, layout conversion, mapped-host
transactions and complete-call overhead across transfer sizes and mappings.
The selected reference remains the cooperative SM-output implementation:
four warps, two 16 KiB shared buffers, cached layer/page addresses and coalesced
host vector stores. Bulk/TMA operations read only wide local input; host output
uses SM stores. The fixed plan is 256 blocks by 128 threads on every case.

The three completed evaluations of that kernel at `07b45221b` measured
1.021875x–1.032929x and improved all 24 cases. Three results were missing, so
this is partial evidence, not a qualified six-result reference. It does not
establish a same-protocol advantage over simple vectorization or uniform
candidate performance across admitted host classes. The earlier valid 0.911076x
TMA-output result remains in the evidence.

The proposal's headroom qualification section explicitly directs reporting a
narrow link-bound outcome for human review rather than weakening the baseline,
dropping cases or amplifying noise with a lower target. The remaining question
is whether this preserved scope has sufficient optimization surface. This PR
does not describe that question as resolved.

## Baseline

The strong starter is the unchanged SGLang 64-bit direct copy algorithm with
its measured global 32×128 launch. Its source, plan and machine-code section
are preserved. No delay or redundant work is introduced to manufacture gain.

The previous `8817daae2` baseline completed five evaluations with identity
speedups 0.999455x–1.000276x. Test 3 stopped on a trusted-only latency-mode
check; the collection remains failure. The completion repair requires a new
full baseline. Current results must be taken from the commit-scoped workflow
and evidence ledger, not inferred from these older measurements.

## How it is verified and scored

A separate CPU supervisor owns the authoritative wall clock and pristine
oracle. The CUDA worker runs as UID 2000 under the audited UVM guard. Read-only
cubins reject external device symbols and module storage. Every invocation,
including warmups, starts from fresh non-answer destination contents and checks
all destination/source/mapping/guard bytes. No-copy and stale-answer negative
controls remain mandatory.

The current completion path first queries both work streams, then performs
the existing context-wide synchronization before reporting completion. All of
that work stays inside the external CPU timing interval. Actual CUDA scheduling
flags are recorded as diagnostics, not used to select hosts. The prior context
already requested SPIN; the old trace does not prove synchronization was the
cause of its 3.2 ms latency mode. CPU checks are not a hosted resolution claim.

Both evaluators retain identical Gen5 x16 and UVM admission before submitted
compilation or timing. Pre-test hardware refusals report a reason without a
reward. Post-test measurement failures report no reward and do not request a
favorable-host retry. No host-class or candidate-performance filter is added.

After two checked warmup pairs, each of the nine 4/16 MiB cases uses 192 timed
pairs; each of the fifteen large cases uses 12. Orders are balanced. Each case
uses the geometric mean of its two execution-order-specific Q25 latency ratios;
the aggregate is the equally weighted geometric mean across all 24 cases.
Every raw timing and output check is retained. Fourteen trusted identity
controls retain the existing bias and second-mode limits. Protocol/source
receipts distinguish the new completion path from older measurements.

For valid output, reward is `clip((speedup - 1) / (1.05 - 1), 0, 1)`; invalid
submissions receive zero. Infrastructure failures are not invalid submissions
or zero rewards. Validation and verifier retain equivalent required numeric
outputs. The installed normalization helper is readable; AUTHOR_NOTES.md gives
the current guide/static-contract justification and requests reviewer
disposition of that Minor. No helper secrecy or acceptance is claimed.

Before platform Check-in, require passing push checks, all six normal baseline
results and current implementation QA with each finding fixed or technically
justified. Check-in notes must identify the exact source, measurements and
remaining headroom/host-consistency limits. Human suitability review is distinct
from the later calibration, six agent rollouts and Final Sign-off requirements.

## Resources

One H100 SM90 GPU; 8 CPUs; 32 GiB host RAM; 40 GiB disk; 256 MiB supplied GPU
scratch. CUDA 12.8.1 is pinned by image digest and NumPy by version. The audited
guard requires native Linux x86_64 on the hosted runtime. The agent is offline
with the project's 12-hour trial budget; device compilation has a 300-second
limit, calls 30 seconds, and full evaluation a 7000-second execution budget.
Quick validation covers scattered 4 MiB, 16 MiB, 128 MiB and 1 GiB cases plus
correctness edges; its aggregate does not replace full validation.

## Sources and licences

SGLang revision `efc9849520216b31b8a4a4322399e47e8dbde067`, Apache-2.0. The
repository is MIT-licensed. The UVM guard adapts PR #165; provenance and exact
driver-family audits remain in both runtime copies. Device-algorithm references
and validation limits are recorded in `solution/reference/TMA_NOTES.md`.
