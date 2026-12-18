// Copyright 2023-2024 SGLang Team. Licensed under Apache-2.0.
// Adapted: fixed device ABI, BF16-only layer-first -> page-first,
// no framework wrappers. Original warp traversal and 64-bit PTX copy preserved.
// Source: sgl-project/sglang, efc9849520216b31b8a4a4322399e47e8dbde067,
// python/sglang/kernels/aot/csrc/kvcacheio/transfer.cu.
#include "writeback_abi.cuh"

__device__ __forceinline__ void copy_row(
    int lane, const uint16_t* from, uint16_t* to, uint32_t width) {
  const uint64_t* src = reinterpret_cast<const uint64_t*>(from);
  uint64_t* dst = reinterpret_cast<uint64_t*>(to);
#pragma unroll
  for (int j = lane; j < static_cast<int>(width / 4); j += 32) {
    uint64_t value;
    asm volatile("ld.global.nc.b64 %0,[%1];" : "=l"(value) : "l"(src + j) : "memory");
    asm volatile("st.global.cg.b64 [%0],%1;" :: "l"(dst + j), "l"(value) : "memory");
  }
}

extern "C" __global__ void writeback(WritebackArgs a) {
  uint32_t tid = blockIdx.x * blockDim.x + threadIdx.x;
  uint32_t warp = tid / 32;
  int lane = tid % 32;
  for (uint32_t i = 0; i < a.items_per_warp; ++i) {
    uint32_t item = warp * a.items_per_warp + i;
    if (item >= a.pages * 64) break;
    int64_t src_token = a.src_indices[item];
    int64_t dst_token = a.dst_indices[item];
    for (uint32_t layer = 0; layer < a.layers; ++layer) {
      const auto* k = reinterpret_cast<const uint16_t*>(a.src_k_layers[layer]);
      const auto* v = reinterpret_cast<const uint16_t*>(a.src_v_layers[layer]);
      uint64_t dst_offset = (dst_token * a.layers + layer) * a.width;
      copy_row(lane, k + src_token * a.width, a.dst_k + dst_offset, a.width);
      copy_row(lane, v + src_token * a.width, a.dst_v + dst_offset, a.width);
    }
  }
}

// Copyright 2023-2024 SGLang Team. Apache-2.0; see environment/workspace/provenance/.
// Adapted from hicache_relayout_kernel in SGLang relayout.cuh at
// efc9849520216b31b8a4a4322399e47e8dbde067. Changes: fixed WritebackArgs ABI,
// runtime row width, expanded token indices, current-chunk offsets, uint4 copies.
// Author comparator only. This file is NOT copied into the agent image.
#include "writeback_abi.cuh"

extern "C" __global__ void gather(WritebackArgs a) {
  uint64_t vectors_per_row = a.width / 8;
  uint64_t total = uint64_t(a.chunk_pages) * 64 * a.layers * vectors_per_row;
  uint64_t stride = uint64_t(gridDim.x) * blockDim.x;
  for (uint64_t i = uint64_t(blockIdx.x) * blockDim.x + threadIdx.x; i < total; i += stride) {
    uint64_t vector = i % vectors_per_row;
    uint64_t layer = (i / vectors_per_row) % a.layers;
    uint64_t token = i / (vectors_per_row * a.layers);
    uint64_t source_token = a.src_indices[a.first_page * 64 + token];
    const auto* k = reinterpret_cast<const uint4*>(a.src_k_layers[layer]);
    const auto* v = reinterpret_cast<const uint4*>(a.src_v_layers[layer]);
    reinterpret_cast<uint4*>(a.scratch_k)[i] = k[source_token * vectors_per_row + vector];
    reinterpret_cast<uint4*>(a.scratch_v)[i] = v[source_token * vectors_per_row + vector];
  }
}

// Author comparison kernel. The complete page-major destination index is
// vectorized across width; source layers remain independent allocations.
extern "C" __global__ void direct_vector(WritebackArgs a) {
  const uint64_t vectors = a.width / 8;
  const uint64_t rows = uint64_t(a.pages) * 64 * a.layers;
  for (uint64_t i = uint64_t(blockIdx.x) * blockDim.x + threadIdx.x;
       i < rows * vectors; i += uint64_t(gridDim.x) * blockDim.x) {
    const uint64_t col = i % vectors;
    const uint64_t row = i / vectors;
    const uint64_t layer = row % a.layers;
    const uint64_t token = row / a.layers;
    const uint64_t src = uint64_t(a.src_indices[token]) * vectors + col;
    const uint64_t dst = (uint64_t(a.dst_indices[token]) * a.layers + layer) * vectors + col;
    const auto* k = reinterpret_cast<const uint4*>(a.src_k_layers[layer]);
    const auto* v = reinterpret_cast<const uint4*>(a.src_v_layers[layer]);
    reinterpret_cast<uint4*>(a.dst_k)[dst] = k[src];
    reinterpret_cast<uint4*>(a.dst_v)[dst] = v[src];
  }
}

// Author optimization candidates; never copied into the agent image.
// A warp owns a row. Specialization removes per-vector 64-bit div/mod and
// reuses each row's mapping/layer pointers across all its 16-byte vectors.
// Four K/V vector pairs are loaded before issuing the corresponding stores.
#include "writeback_abi.cuh"
#if !defined(__CUDA_ARCH__)
#include <cstring>
#endif

namespace hicache_warp {
__device__ __forceinline__ uint4 read_vector(const uint4* pointer) {
#if defined(__CUDA_ARCH__)
  uint4 value;
  asm volatile("ld.global.nc.v4.u32 {%0,%1,%2,%3}, [%4];"
               : "=r"(value.x), "=r"(value.y), "=r"(value.z), "=r"(value.w)
               : "l"(pointer) : "memory");
  return value;
#else
  uint4 value;  // CPU tests exercise the same indexing and dispatch code.
  std::memcpy(&value, pointer, sizeof(value));
  return value;
#endif
}

template<bool THROUGH>
__device__ __forceinline__ void write_vector(uint4* pointer, uint4 value) {
#if defined(__CUDA_ARCH__)
  if constexpr (THROUGH)
    asm volatile("st.global.wt.v4.u32 [%0], {%1,%2,%3,%4};" :: "l"(pointer),
                 "r"(value.x), "r"(value.y), "r"(value.z), "r"(value.w) : "memory");
  else
    asm volatile("st.global.cg.v4.u32 [%0], {%1,%2,%3,%4};" :: "l"(pointer),
                 "r"(value.x), "r"(value.y), "r"(value.z), "r"(value.w) : "memory");
#else
  std::memcpy(pointer, &value, sizeof(value));
#endif
}

template<unsigned L, unsigned WIDTH, bool STAGED, bool THROUGH>
__device__ __forceinline__ void copy(WritebackArgs a) {
  const unsigned layers = L ? L : a.layers;
  const unsigned vectors = (WIDTH ? WIDTH : a.width) / 8;
  const unsigned tokens = (STAGED ? a.chunk_pages : a.pages) * 64;
  const unsigned lane = threadIdx.x & 31;
  const unsigned warp = blockIdx.x * (blockDim.x / 32) + threadIdx.x / 32;
  const unsigned stride = gridDim.x * (blockDim.x / 32);
  // Destination-major rows for host writes; source-major rows for gathering
  // into device scratch. Both preserve request order in the produced layout.
  for (unsigned row = warp; row < tokens * layers; row += stride) {
    const unsigned layer = STAGED ? row / tokens : row % layers;
    const unsigned token = STAGED ? row % tokens : row / layers;
    const unsigned mapping = token + (STAGED ? a.first_page * 64 : 0);
    const unsigned source_offset = unsigned(a.src_indices[mapping]) * vectors;
    const auto* k = reinterpret_cast<const uint4*>(a.src_k_layers[layer]) + source_offset;
    const auto* v = reinterpret_cast<const uint4*>(a.src_v_layers[layer]) + source_offset;
    const unsigned destination_row = STAGED ? token * layers + layer
        : unsigned(a.dst_indices[token]) * layers + layer;
    auto* out_k = reinterpret_cast<uint4*>(STAGED ? a.scratch_k : a.dst_k) + destination_row * vectors;
    auto* out_v = reinterpret_cast<uint4*>(STAGED ? a.scratch_v : a.dst_v) + destination_row * vectors;
#pragma unroll
    for (unsigned group = 0; group < vectors / 32; group += 4) {
      uint4 values_k[4], values_v[4];
#pragma unroll
      for (unsigned i = 0; i < 4; ++i) {
        if (group + i < vectors / 32) {
          const unsigned column = (group + i) * 32 + lane;
          values_k[i] = read_vector(k + column);
          values_v[i] = read_vector(v + column);
        }
      }
#pragma unroll
      for (unsigned i = 0; i < 4; ++i) {
        if (group + i < vectors / 32) {
          const unsigned column = (group + i) * 32 + lane;
          write_vector<THROUGH>(out_k + column, values_k[i]);
          write_vector<THROUGH>(out_v + column, values_v[i]);
        }
      }
    }
  }
}

template<unsigned L, bool STAGED, bool THROUGH>
__device__ __forceinline__ void width_dispatch(WritebackArgs a) {
  switch (a.width) {
    case 256: copy<L, 256, STAGED, THROUGH>(a); break;
    case 512: copy<L, 512, STAGED, THROUGH>(a); break;
    case 1024: copy<L, 1024, STAGED, THROUGH>(a); break;
    case 2048: copy<L, 2048, STAGED, THROUGH>(a); break;
    default: copy<L, 0, STAGED, THROUGH>(a); break;
  }
}

template<bool STAGED, bool THROUGH>
__device__ __forceinline__ void dispatch(WritebackArgs a) {
  switch (a.layers) {
    case 16: width_dispatch<16, STAGED, THROUGH>(a); break;
    case 32: width_dispatch<32, STAGED, THROUGH>(a); break;
    case 64: width_dispatch<64, STAGED, THROUGH>(a); break;
    default: width_dispatch<0, STAGED, THROUGH>(a); break;
  }
}
}  // namespace hicache_warp

extern "C" __global__ void direct_warp_cg(WritebackArgs a) {
  hicache_warp::dispatch<false, false>(a);
}
extern "C" __global__ void direct_warp_wt(WritebackArgs a) {
  hicache_warp::dispatch<false, true>(a);
}
extern "C" __global__ void gather_warp(WritebackArgs a) {
  hicache_warp::dispatch<true, false>(a);
}

// Author-only candidates. See RESEARCH.md for pinned primary sources.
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

// Author gather kernels. One CTA processes a page/layer tile, preserving
// contiguous vector writes while reusing the page mapping across its rows.
// No specialization on benchmark shapes, mapping labels or input contents.
#include "writeback_abi.cuh"

namespace hicache_tiles {
__device__ __forceinline__ unsigned population(unsigned bits) {
#if defined(__CUDA_ARCH__)
  return __popc(bits);
#else
  return __builtin_popcount(bits);
#endif
}

__device__ __forceinline__ unsigned first_set(unsigned bits) {
#if defined(__CUDA_ARCH__)
  return __ffs(bits);
#else
  return __builtin_ffs(bits);
#endif
}

__device__ __forceinline__ unsigned destination_at_rank(unsigned m0, unsigned m1, unsigned m2,
                                                       unsigned m3, unsigned rank) {
  unsigned bits = m0, base = 0;
  if (rank >= population(bits)) {
    rank -= population(bits); bits = m1; base = 32;
    if (rank >= population(bits)) {
      rank -= population(bits); bits = m2; base = 64;
      if (rank >= population(bits)) {
        rank -= population(bits); bits = m3; base = 96;
      }
    }
  }
  for (unsigned i = 0; i < rank; ++i) bits &= bits - 1;
  return base + first_set(bits) - 1;
}

template<bool SORTED>
__device__ __forceinline__ unsigned request_page(WritebackArgs a, unsigned page) {
  const unsigned ordinal = a.first_page + page;
  if constexpr (!SORTED) return ordinal;
#if defined(__CUDA_ARCH__)
  // Four register bitsets cover the entire 128-page pool. A warp constructs
  // their union, finds the requested order statistic, then its source request
  // index. No sorting buffer, module state, extra launch or host-to-device copy.
  const unsigned lane = threadIdx.x & 31;
  unsigned m0 = 0, m1 = 0, m2 = 0, m3 = 0;
  for (unsigned i = lane; i < a.pages; i += 32) {
    const unsigned d = unsigned(a.dst_indices[i * 64]) / 64;
    const unsigned bit = 1u << (d & 31);
    m0 |= d < 32 ? bit : 0;
    m1 |= d >= 32 && d < 64 ? bit : 0;
    m2 |= d >= 64 && d < 96 ? bit : 0;
    m3 |= d >= 96 ? bit : 0;
  }
  m0 = __reduce_or_sync(0xffffffff, m0);
  m1 = __reduce_or_sync(0xffffffff, m1);
  m2 = __reduce_or_sync(0xffffffff, m2);
  m3 = __reduce_or_sync(0xffffffff, m3);
  const unsigned destination = destination_at_rank(m0, m1, m2, m3, ordinal);
  unsigned request = 0;
  for (unsigned first = 0; first < a.pages; first += 32) {
    const unsigned i = first + lane;
    const bool match = i < a.pages && unsigned(a.dst_indices[i * 64]) / 64 == destination;
    const unsigned lanes = __ballot_sync(0xffffffff, match);
    if (lanes) request = first + __ffs(lanes) - 1;
  }
  return request;
#else
  // Independent scalar path for CPU indexing checks; GPU bitset collectives
  // are additionally exercised by hosted generic/boundary/full-pool checks.
  for (unsigned request = 0; request < a.pages; ++request) {
    unsigned rank = 0;
    for (unsigned i = 0; i < a.pages; ++i)
      rank += a.dst_indices[i * 64] < a.dst_indices[request * 64];
    if (rank == ordinal) return request;
  }
  return a.pages;
#endif
}

template<unsigned WIDTH, bool SORTED>
__device__ __forceinline__ void gather(WritebackArgs a) {
  const unsigned vectors = (WIDTH ? WIDTH : a.width) / 8;
  constexpr unsigned TILE_LAYERS = 4;
  const unsigned groups = (a.layers + TILE_LAYERS - 1) / TILE_LAYERS;
  for (unsigned tile = blockIdx.x; tile < a.chunk_pages * groups; tile += gridDim.x) {
    const unsigned page = tile / groups;
    const unsigned first_layer = (tile % groups) * TILE_LAYERS;
    const unsigned layers = a.layers - first_layer < TILE_LAYERS
        ? a.layers - first_layer : TILE_LAYERS;
    const unsigned mapping_page = request_page<SORTED>(a, page);
    const unsigned total = 64 * layers * vectors;
    for (unsigned i = threadIdx.x; i < total; i += blockDim.x) {
      const unsigned column = i % vectors;
      const unsigned row = i / vectors;
      const unsigned layer = first_layer + row % layers;
      const unsigned token = row / layers;
      const size_t source = size_t(a.src_indices[mapping_page * 64 + token]) * vectors;
      const auto* k = reinterpret_cast<const uint4*>(a.src_k_layers[layer]);
      const auto* v = reinterpret_cast<const uint4*>(a.src_v_layers[layer]);
      const uint4 value_k = k[source + column];
      const uint4 value_v = v[source + column];
      const size_t output = ((size_t(page) * 64 + token) * a.layers + layer) * vectors + column;
      reinterpret_cast<uint4*>(a.scratch_k)[output] = value_k;
      reinterpret_cast<uint4*>(a.scratch_v)[output] = value_v;
    }
  }
}

template<bool SORTED>
__device__ __forceinline__ void dispatch(WritebackArgs a) {
  switch (a.width) {
    case 256: gather<256, SORTED>(a); break;
    case 512: gather<512, SORTED>(a); break;
    case 1024: gather<1024, SORTED>(a); break;
    case 2048: gather<2048, SORTED>(a); break;
    default: gather<0, SORTED>(a); break;
  }
}
}

extern "C" __global__ void gather_tiles(WritebackArgs a) { hicache_tiles::dispatch<false>(a); }
extern "C" __global__ void gather_sorted_tiles(WritebackArgs a) { hicache_tiles::dispatch<true>(a); }
