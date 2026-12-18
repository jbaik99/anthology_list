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
