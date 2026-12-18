## Task

Optimize complete GPU-to-host KV-cache page write-back with layout conversion and bit-exact output. Submissions provide CUDA device sources and a declarative execution plan through the fixed direct or staged ABI.

The primary matrix is the approved proposal's original eight geometries with all three mapping modes: 24 equally weighted performance cases, 4 MiB–1 GiB. All fifteen large cases contribute to the metric.

## Why it matters for AI research

KV-cache write-back frees GPU capacity while preserving cached attention data. Indexed copies must also rearrange separate layer tensors into a token-first host pool. The task isolates that operation without model weights or a serving stack.

## What makes it hard

Useful changes must reduce complete-call latency across mappings and request geometries, including layout conversion, host-transfer efficiency and pipeline overhead. Large transfers already show approximately 50–52 GB/s on hosted runs; this observation is not a demonstrated physical ceiling. Small requests expose scheduling and instruction overhead, but their measurements need enough repetitions to distinguish real improvements from host variation.

The reference uses four warps, two 16 KiB shared buffers and coalesced SM vector stores to mapped host memory. Bulk/TMA copies are used only for wide GPU-to-shared input. The launch remains fixed at 256 blocks × 128 threads.

## Baseline

The unchanged SGLang b64 direct algorithm uses the measured global 32-block × 128-thread launch. Local SM90 builds confirm its machine-code section is identical in identity, vector, row-owned and experimental TMA packages.

## How it is verified and scored

A separate CPU supervisor owns timing and pristine references. The candidate worker runs as UID 2000 under an audited process-local UVM guard. Submission modules reject external device symbols and module-level global/constant storage. Every invocation, including warmups, starts with fresh non-answer destination contents and receives full destination, source, mapping and guard checks. No-copy and already-present-answer negative controls remain required.

Before each timed call, an independent trusted wake operates on separate buffers. After two checked warmup pairs, each of the nine 4/16 MiB cases uses 192 timed pairs; each of the fifteen large cases uses 12. Per-case speedup is obtained by taking the median paired log latency ratio within each execution order, averaging the two medians and exponentiating. The aggregate gives all 24 cases equal weight. External CPU timing includes stream-completion polling and the final context synchronization.

Reward is `clip((speedup - 1) / (target - 1), 0, 1)` for a valid submission and zero for an invalid one. Both images install byte-identical result helpers outside `/workspace`, and runtime settings no longer expose the normalization anchor. This organization does not claim that container root cannot inspect installed infrastructure. The engineering target remains explicit in `instruction.md`.

Large-transfer latency contributes equally to the primary metric; correctness and the per-call timeout remain mandatory. Both full validators require Gen5 x16 and UVM admission. Infrastructure/admission failures do not masquerade as candidate scores. Timing-protocol and source receipts distinguish measurements across revisions.

## Resources

One H100 SM90 GPU; 8 CPUs; 32 GiB host memory; 40 GiB disk; 256 MiB supplied GPU scratch. CUDA 12.8.1 image pinned by digest and NumPy 2.2.6. Agent runtime is 43,200 seconds with no network; full evaluation has a 7,000-second execution budget and a 30-second per-call limit. Dependencies are installed during image construction.

## Sources and licences

SGLang revision `efc9849520216b31b8a4a4322399e47e8dbde067`, Apache-2.0. The UVM guard adapts [PR #165](https://github.com/anthology-research/inference-optimization-1/pull/165); both provenance files record the original blobs and changes. The repository carries the MIT licence. Device-algorithm adaptations and the licence are in both provenance directories. The exact driver-family audit and UVM access-control justification remain in `runtime/uvm_guard/UPSTREAM_AUDIT.md` and `PROVENANCE.md`. The independent bulk-copy experiment follows NVIDIA PTX semantics; engineering references and device-validation limits are recorded in `solution/reference/TMA_NOTES.md`.