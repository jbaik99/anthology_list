## Submitted solution

The committed reference uses `direct_tma_rows` with one fixed 16-block,
128-thread launch for requests of one through eight pages, across all supported
layers, widths and mapping modes. Empty requests and requests of nine or more
pages retain the unchanged upstream b64 copy and 32x128 launch. This is a
predeclared public request-size policy, not selection from case timings.

Each tile owns two adjacent layers and a power-of-two token slice of one page,
separately for K/V. Descriptor-free SM90 bulk loads copy source rows into shared
memory; CTA threads transpose them into token-major order; bulk stores write
contiguous layer segments to the mapped host pool. Two input/output buffer pairs
overlap these stages. Adjacent CTAs cover adjacent layer pairs of one token
slice, exposing layers concurrently and grouping writes within host rows.
All bytes remain opaque BF16 storage. Odd layers, generic
widths, boundary pages and repeated source pages use actual request indices.

The implementation uses 32,784 bytes of static shared memory, explicit async
proxy fences, per-buffer transaction barriers and complete bulk-group waits
before reuse and exit. The unchanged trusted runtime still owns all pointers,
allocations, timing and final context synchronization. No host ABI is added.

## Experiments

This source is the single implementation selected for final GPU validation.
It has no hosted latency result yet. Earlier 1.0583–1.0883x measurements belong
to the preserved row-owned control, not this implementation.

Local CUDA 12.8 compilation produces SM90 code with 40 registers, eight stack
bytes and no spills. The actual tile/address/transpose helpers pass CPU checks
across 152 scenarios, including complete bytes, source/mapping preservation,
guards, unselected data, generic dimensions and request tails. CPU copies stand
in for async engines: they do not establish device ordering or GPU performance.

Reproduction: package this source and the fixed plan, then run the supplied full
validation. Retain every primary and large-transfer result and compare the
fixed simple-vector control on the same timing protocol. All original 24
proposal cases contribute equally, including the fifteen large transfers. No target change,
validation subprocess or experiment runs during packaging.
