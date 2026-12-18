// Author-only candidates. See RESEARCH.md for pinned primary sources.
#pragma once
// Independently implemented for WritebackArgs; no upstream source is copied.
// Compare token-owned and source-striped traversal at identical launch geometry.
#include "writeback_abi.cuh"
#if !defined(__CUDA_ARCH__)
#include <cstring>
#endif

namespace hicache_subwarp {
__device__ __forceinline__ uint4 load(const uint4* pointer) {
#if defined(__CUDA_ARCH__)
  uint4 v;
  asm volatile("ld.global.L1::no_allocate.v4.u32 {%0,%1,%2,%3}, [%4];"
               : "=r"(v.x), "=r"(v.y), "=r"(v.z), "=r"(v.w) : "l"(pointer) : "memory");
  return v;
#else
  uint4 v;
  std::memcpy(&v, pointer, sizeof(v));
  return v;
#endif
}
__device__ __forceinline__ void store(uint4* pointer, uint4 v) {
#if defined(__CUDA_ARCH__)
  asm volatile("st.global.L1::no_allocate.v4.u32 [%0], {%1,%2,%3,%4};"
               :: "l"(pointer), "r"(v.x), "r"(v.y), "r"(v.z), "r"(v.w) : "memory");
#else
  std::memcpy(pointer, &v, sizeof(v));
#endif
}

template<unsigned LANES, unsigned WIDTH>
__device__ __forceinline__ void row(const uint4* k, const uint4* v,
                                  uint4* out_k, uint4* out_v, unsigned width) {
  const unsigned vectors = (WIDTH ? WIDTH : width) / 8;
  const unsigned lane = threadIdx.x % LANES;
  // Bound live storage even for 4096-byte rows. A fully unrolled complete row
  // at eight lanes can otherwise use more than 255 registers for K and V.
  for (unsigned base = 0; base < vectors; base += 4 * LANES) {
    uint4 keys[4], values[4];
#pragma unroll
    for (unsigned i = 0; i < 4; ++i) {
      const unsigned column = base + i * LANES + lane;
      if (column < vectors) {
        keys[i] = load(k + column);
        values[i] = load(v + column);
      }
    }
#pragma unroll
    for (unsigned i = 0; i < 4; ++i) {
      const unsigned column = base + i * LANES + lane;
      if (column < vectors) {
        store(out_k + column, keys[i]);
        store(out_v + column, values[i]);
      }
    }
  }
}

template<unsigned LANES, unsigned WIDTH, bool STRIPED>
__device__ __forceinline__ void copy(WritebackArgs a) {
  const unsigned vectors = (WIDTH ? WIDTH : a.width) / 8;
  const unsigned group = (blockIdx.x * blockDim.x + threadIdx.x) / LANES;
  const unsigned groups = gridDim.x * blockDim.x / LANES;
  const unsigned tokens = a.pages * 64;
  if constexpr (!STRIPED) {
    // One subgroup keeps a token's mappings live across all layers.
    for (unsigned token = group; token < tokens; token += groups) {
      const size_t src = size_t(a.src_indices[token]) * vectors;
      const size_t dst = size_t(a.dst_indices[token]) * a.layers * vectors;
      for (unsigned layer = 0; layer < a.layers; ++layer) {
        row<LANES, WIDTH>(reinterpret_cast<const uint4*>(a.src_k_layers[layer]) + src,
                         reinterpret_cast<const uint4*>(a.src_v_layers[layer]) + src,
                         reinterpret_cast<uint4*>(a.dst_k) + dst + layer * vectors,
                         reinterpret_cast<uint4*>(a.dst_v) + dst + layer * vectors, a.width);
      }
    }
  } else {
    // A subgroup keeps layer pointers live while reading eight adjacent request
    // tokens. Stripes never cross a 64-token page, but every token's mapping is
    // still read from the ABI; correctness does not assume sorted page IDs.
    constexpr unsigned STRIPE = 8;
    for (unsigned item = group; item < tokens / STRIPE * a.layers; item += groups) {
      const unsigned layer = item % a.layers;
      const unsigned first = item / a.layers * STRIPE;
      const auto* k = reinterpret_cast<const uint4*>(a.src_k_layers[layer]);
      const auto* v = reinterpret_cast<const uint4*>(a.src_v_layers[layer]);
      for (unsigned token = first; token < first + STRIPE; ++token) {
        const size_t src = size_t(a.src_indices[token]) * vectors;
        const size_t dst = (size_t(a.dst_indices[token]) * a.layers + layer) * vectors;
        row<LANES, WIDTH>(k + src, v + src, reinterpret_cast<uint4*>(a.dst_k) + dst,
                         reinterpret_cast<uint4*>(a.dst_v) + dst, a.width);
      }
    }
  }
}

template<unsigned LANES, bool STRIPED>
__device__ __forceinline__ void dispatch(WritebackArgs a) {
  switch (a.width) {
    case 256: copy<LANES, 256, STRIPED>(a); break;
    case 512: copy<LANES, 512, STRIPED>(a); break;
    case 1024: copy<LANES, 1024, STRIPED>(a); break;
    case 2048: copy<LANES, 2048, STRIPED>(a); break;
    default: copy<LANES, 0, STRIPED>(a); break;
  }
}
}  // namespace hicache_subwarp

extern "C" __global__ void direct_subwarp8(WritebackArgs a) { hicache_subwarp::dispatch<8, false>(a); }
extern "C" __global__ void direct_subwarp16(WritebackArgs a) { hicache_subwarp::dispatch<16, false>(a); }
extern "C" __global__ void direct_striped8(WritebackArgs a) { hicache_subwarp::dispatch<8, true>(a); }
extern "C" __global__ void direct_striped16(WritebackArgs a) { hicache_subwarp::dispatch<16, true>(a); }
