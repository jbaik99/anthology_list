## Background

Moving KV-cache pages from GPU memory to host memory makes GPU capacity
available for other work. The transfer also needs to rearrange data from
separate per-layer tensors into the host pool's layout. Efficient write-back
requires balancing data movement, layout conversion, and scheduling overhead
across different transfer sizes.

The supplied baseline uses SGLang's direct GPU-to-host copy algorithm. Improve
this standalone write-back operation while preserving every copied bit. Model
execution and serving policies are outside the task.

## Task

Minimize complete write-back latency across the workloads below. Seek the
largest repeatable aggregate speedup while preserving correctness.

Each K and V source layer is contiguous BF16 storage with shape `[8192, D]`.
Each host destination is `[8192, L, D]`. A page contains 64 tokens; each pool has
128 pages. Page mappings preserve token order within each page, but source and
destination page order can differ. Destination pages are unique. K, V, source,
and destination allocations do not alias. The required operation is:

```python
dst_k[dst_indices, l, :] = src_k_layers[l][src_indices, :]
dst_v[dst_indices, l, :] = src_v_layers[l][src_indices, :]
```

Submit the following under `/workspace/submission/`:

- `kernels.cu`: CUDA device kernels using `/workspace/writeback_abi.cuh`.
- Optional flat `.cuh` headers, excluding a replacement `writeback_abi.cuh`.
- `plan.json`: a plan following `/workspace/plan_schema.json`.
- `summary.md`: document experiments, measurements, the final method, and
  reproduction steps. Its presence and headings do not affect correctness or
  performance acceptance. Other notes and helper files are ignored.

Start by copying `/workspace/starter/kernels.cu`,
`/workspace/starter/plan.json`, and `/workspace/starter/summary.md` into
`/workspace/submission/`. Edit those copies. Entry points are CUDA kernels with
the signature `extern "C" __global__ void name(WritebackArgs args)`.

Plans select direct mapped-host writes or a GPU gather followed by device-to-host
copies. See `/workspace/runtime/CONTRACT.md`
for the execution interface and supported plan options. Upstream attribution
and the licence are in `/workspace/provenance/`.

Full validation requires a full-width PCIe Gen5 x16 link. If that link is
unavailable, validation reports the hardware problem and produces no performance
result. Quick validation also supports Gen4 x16 for development. It marks those
timings as unrepresentative of full validation in its output and quick.json.
Use that feedback to check correctness and iterate; use Gen5 x16 full validation
for the complete performance measure.

Validate using:

```bash
bash /workspace/validation/val.sh --quick
bash /workspace/validation/val.sh
```

Quick validation runs the 4 MiB, 16 MiB, 128 MiB and 1 GiB geometries in scattered
mode, plus four correctness edges. It omits other geometries and mapping modes.
It uses four timed pairs with checked warmups and omits full stability checks;
its aggregate is not the complete workload metric. Full validation covers the
following geometries with contiguous, permuted, and scattered page mappings,
plus correctness edge cases. Run full validation on the final submitted files.

| L | D | Pages | K+V payload |
|---:|---:|---:|---:|
| 16 | 256 | 4 | 4 MiB |
| 16 | 1024 | 4 | 16 MiB |
| 32 | 256 | 8 | 16 MiB |
| 32 | 1024 | 16 | 128 MiB |
| 64 | 512 | 16 | 128 MiB |
| 16 | 2048 | 64 | 512 MiB |
| 64 | 1024 | 32 | 512 MiB |
| 64 | 1024 | 64 | 1 GiB |

All eight geometries use contiguous, permuted and scattered page mappings,
giving 24 performance workloads. Every workload has equal weight, including
all fifteen 128 MiB–1 GiB cases. Full validation checks correctness and measures
complete-call latency on all of them. Inspect individual regressions as well as
the aggregate when choosing a solution.

## Constraints

- Preserve all BF16 storage bits, source data, mappings, and unselected
  destination regions. Complete every requested copy using the current input.
- Optimize the submitted device sources and execution plan; keep the supplied
  runtime, ABI, starter assets, input generation, and validation unchanged.
- Use one GPU and at most 256 MiB of supplied scratch across K/V and all slots.
  Access only the buffers and chunk ranges provided by the ABI. Host callbacks,
  device allocation, and device-side child launches are unsupported.
- Plan rules may depend only on `L`, `D`, and requested page count.
- Each write-back call must complete within 30 seconds. Device compilation has
  a 300-second limit. Full validation has a 7000-second execution budget; an
  overrun caused predominantly by submitted execution (more than half of elapsed
  validation time, including the active call) invalidates the submission.
  An evaluation-system overrun reports an error without a performance result.
  Compiler inputs are limited to `kernels.cu` and 32 flat `.cuh` headers, each
  at most 1 MiB and 4 MiB total; `plan.json` is at most 1 MiB.
- Work offline with no internet access. Submit source and configuration that
  use the supplied interface and installed toolchain; include any additional
  device-source headers in the submission.

## Success Criteria

Outputs must exactly match the specified indexed copy, including BF16 bit-level
edge patterns. Sources, mappings, and unselected destination regions must remain
unchanged. Support empty transfers, single pages, boundary pages, and partial
staging chunks as well as the performance workloads.

The primary measure is complete-call CPU-visible latency, including request
dispatch, launches, descriptor construction, transfers, pipeline waits and
completion synchronization. Each pair contributes its log baseline-to-submission
latency ratio. For each workload, take the median separately for each execution
order, average the two median log ratios and exponentiate. Aggregate speedup is
the geometric mean of these per-workload speedups across the 24 performance
workloads, with equal weight for each workload. Reported per-module latency
uses the geometric mean of its two order-specific log-space median latencies.

The current performance target is **1.05x aggregate speedup over the supplied baseline**.
Submit the fastest correct implementation supported by full validation results.
Validation reports complete-call latency, payload bandwidth and speedup to
support performance improvement. Inspect the individual workloads as well as
the aggregate, and run full validation on the final submission.
