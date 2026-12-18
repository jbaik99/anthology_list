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
