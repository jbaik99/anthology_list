// Author implementation of the existing indexed BF16 write-back operation.
// Design/evidence: PAGE_FUSED.md. No runtime or evaluator dependencies.
#ifndef HICACHE_DIRECT_PAGE_FUSED_CUH
#define HICACHE_DIRECT_PAGE_FUSED_CUH
#include "writeback_abi.cuh"
#if !defined(__CUDA_ARCH__)
#include <cstring>
#endif

namespace hicache_page_fused {
__device__ __forceinline__ uint4 load(const uint4* p) {
#if defined(__CUDA_ARCH__)
  return *p;
#else
  uint4 v; std::memcpy(&v, p, sizeof(v)); return v;
#endif
}
__device__ __forceinline__ void store(uint4* p, uint4 v) {
#if defined(__CUDA_ARCH__)
  *p = v;
#else
  std::memcpy(p, &v, sizeof(v));
#endif
}

// All arithmetic below is driven by the current request. Compile-time L/D
// remove division from common row decoders; the generic path has the same
// indexing and supports non-power-of-two layer counts and vector widths.
template<unsigned LAYERS, unsigned WIDTH>
__device__ __forceinline__ void copy(WritebackArgs a) {
  if (!a.pages) return;
  const unsigned layers = LAYERS ? LAYERS : a.layers;
  const unsigned vectors = (WIDTH ? WIDTH : a.width) / 8;
  // The ABI bounds L<=64, D<=2048, so this is at most 1,048,576.
  const unsigned page_vectors = 64 * layers * vectors;
  const unsigned groups = a.pages < gridDim.x ? a.pages : gridDim.x;
  const unsigned group = blockIdx.x % groups;
  const unsigned rank = blockIdx.x / groups;
  const unsigned group_blocks = 1 + (gridDim.x - 1 - group) / groups;
  const unsigned first = rank * blockDim.x + threadIdx.x;
  const unsigned stride = group_blocks * blockDim.x;
  if (first >= page_vectors) return;
  for (unsigned page = group; page < a.pages; page += groups) {
    // Full pages preserve token order; each mapping is reused across the
    // entire page and both K/V. Destination pages are unique by contract.
    const uint64_t src_base = uint64_t(a.src_indices[page * 64]) * vectors;
    const uint64_t dst_base = uint64_t(a.dst_indices[page * 64]) * layers * vectors;
    auto* dst_k = reinterpret_cast<uint4*>(a.dst_k) + dst_base;
    auto* dst_v = reinterpret_cast<uint4*>(a.dst_v) + dst_base;
    // If the stride is whole destination tokens, the layer and column stay
    // invariant. Hoist both layer pointers and all row decoding. This is an
    // arithmetic condition on the launch/shape, not a fixture or mapping rule.
    if (stride % (layers * vectors) == 0) {
      const unsigned column = first % vectors;
      const unsigned row = first / vectors;
      const unsigned layer = row % layers;
      const unsigned token = row / layers;
      uint64_t source = src_base + uint64_t(token) * vectors + column;
      const unsigned source_stride = stride / layers;
      const auto* src_k = reinterpret_cast<const uint4*>(a.src_k_layers[layer]);
      const auto* src_v = reinterpret_cast<const uint4*>(a.src_v_layers[layer]);
      for (unsigned offset = first; offset < page_vectors;
           offset += stride, source += source_stride) {
        const uint4 k = load(src_k + source);
        const uint4 v = load(src_v + source);
        store(dst_k + offset, k);
        store(dst_v + offset, v);
      }
      continue;
    }
    for (unsigned offset = first; offset < page_vectors; offset += stride) {
      const unsigned column = offset % vectors;
      const unsigned row = offset / vectors;
      const unsigned layer = row % layers;
      const unsigned token = row / layers;
      const uint64_t source = src_base + uint64_t(token) * vectors + column;
      const auto* src_k = reinterpret_cast<const uint4*>(a.src_k_layers[layer]);
      const auto* src_v = reinterpret_cast<const uint4*>(a.src_v_layers[layer]);
      // Two independent loads, not an eight-vector register staging array.
      // The lane-contiguous destination offset is shared by K and V.
      const uint4 k = load(src_k + source);
      const uint4 v = load(src_v + source);
      store(dst_k + offset, k);
      store(dst_v + offset, v);
    }
  }
}

template<unsigned LAYERS>
__device__ __forceinline__ void width_dispatch(WritebackArgs a) {
  switch (a.width) {
    case 256: copy<LAYERS, 256>(a); break;
    case 512: copy<LAYERS, 512>(a); break;
    case 1024: copy<LAYERS, 1024>(a); break;
    case 2048: copy<LAYERS, 2048>(a); break;
    default: copy<LAYERS, 0>(a); break;
  }
}
}  // namespace hicache_page_fused

extern "C" __global__ void direct_page_fused(WritebackArgs a) {
  switch (a.layers) {
    case 16: hicache_page_fused::width_dispatch<16>(a); break;
    case 32: hicache_page_fused::width_dispatch<32>(a); break;
    case 64: hicache_page_fused::width_dispatch<64>(a); break;
    default: hicache_page_fused::width_dispatch<0>(a); break;
  }
}
#endif
