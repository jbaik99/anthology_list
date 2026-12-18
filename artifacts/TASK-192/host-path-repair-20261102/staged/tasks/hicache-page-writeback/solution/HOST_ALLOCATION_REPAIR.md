# Explicit mapped-host allocation and development feedback

The retained destination now uses one CUDA-owned allocation path:
`cuMemHostAlloc(CU_MEMHOSTALLOC_DEVICEMAP)`, checked by `cuMemHostGetFlags`,
mapped with `cuMemHostGetDevicePointer`, and released by `cuMemFreeHost`.
It uses ordinary CPU caching, including for the full reset and oracle snapshot.
Both timed modules, the independent wake buffers and memory-isolation probes
use that same allocator. No anonymous-mapping registration fallback is selected
from topology, performance or candidate behavior.

This directly implements the allocation-path alternative in the host-consistency
QA finding. It removes the task's separate mmap/first-touch/registration path;
it does not establish that CUDA allocates on the same physical NUMA node or
provides equal bandwidth across VM and bare-metal hosts. The historical records
do not show which allocation property caused their spread. This remains a
specific repair hypothesis, not a measured resolution of the Major.

The allocation header is now included explicitly in the timing protocol receipt.
The protocol is `trusted-order-paired-median-pinned-v13`. The paired statistic,
sample counts, stability thresholds, target, baseline kernel and all 24 equal
weights are unchanged. Existing v12 results remain historical evidence under
their own receipt; they do not qualify this implementation.

Quick validation accepts observed Gen4 x16 hardware as development feedback.
It retains all eight memory-isolation checks, rejects mixed or missing link
receipts, marks unrepresentative timing in stdout, details.json and quick.json,
and never writes reward.json. Full validation still refuses Gen4 before any
submitted module is compiled or run. This restores useful supplied feedback on
an off-class development host. It does not replace the host or make that rollout
equivalent to an admitted Gen5 rollout; the calibration-host concern is mitigated,
not verified as closed.

The CUDA 12.8.1 driver API documents the allocation, mapping and matching free:
https://docs.nvidia.com/cuda/archive/12.8.1/cuda-driver-api/group__CUDA__MEM.html
Write-combined memory is deliberately excluded because required CPU reads are
slow on that caching mode. No extra GPU experiment or dispatch is part of this
local patch preparation.
