# Process-local UVM guard provenance

Derived from Kartik's process-local UVM guard. Original Git blobs:

| File | Blob |
|---|---|
| guard.cc | 8090c373384ef30bdb96c39c32e574f1a54ef261 |
| guard.h | 63d36e72aacfc1b3f369952d8469fa96830e364c |
| driver_adapter.h | eb3dd0fea10ebe11a07300918bbb5a58fbb54598 |

Changes include a renamed symbol prefix and bootstrap integration. Original
attribution is retained. Exact NVIDIA source revisions and driver-specific flag
semantics are recorded in `driver_adapter.h` and `UPSTREAM_AUDIT.md`.

The bootstrap establishes process-local access restrictions before loading CUDA.
Ordinary host stack, heap and mmap memory is not registered with CUDA. Device
access is restricted to explicitly allocated or mapped CUDA buffers. Exact driver
matching and access probes are required; unknown variants fail closed.
