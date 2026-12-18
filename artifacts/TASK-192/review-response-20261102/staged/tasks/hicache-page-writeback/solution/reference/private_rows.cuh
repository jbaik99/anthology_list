// Preserve the cooperative row ownership, without shared memory between a
// producer and its own consumer. Each lane preloads the next private tile.
#pragma once
#include "cooperative_rows.cuh"

namespace hicache_private {
namespace co = hicache_cooperative;

__device__ __forceinline__ uint4 load_vector(const uint4* source) {
#if defined(__CUDA_ARCH__)
  uint4 value;
  asm volatile("ld.global.nc.v4.u32 {%0,%1,%2,%3}, [%4];"
               : "=r"(value.x), "=r"(value.y), "=r"(value.z), "=r"(value.w)
               : "l"(source) : "memory");
  return value;
#else
  return *source;
#endif
}

template<unsigned GROUP, unsigned VECTORS, unsigned ROWS> struct Values {
  static_assert(GROUP >= co::WARPS && GROUP % co::WARPS == 0, "Whole warp groups");
  static_assert(VECTORS % 32 == 0, "Whole vector stripes");
  static constexpr unsigned LOCAL = GROUP / co::WARPS;
  static constexpr unsigned STRIPES = VECTORS / 32;
  static constexpr unsigned COUNT = ROWS * LOCAL * STRIPES;
  uint4 value[COUNT];
};

template<unsigned GROUP, unsigned VECTORS, unsigned ROWS>
__device__ __forceinline__ Values<GROUP,VECTORS,ROWS> load(
    WritebackArgs a, co::Tile tile, const co::Bases<GROUP,false>& bases,
    co::Page& source_page) {
  using V = Values<GROUP,VECTORS,ROWS>;
  V result;
  const size_t token = co::token_index(a.src_indices, tile.token, source_page);
  const unsigned lane = threadIdx.x % 32;
#pragma unroll
  for (unsigned row = 0; row < ROWS; ++row)
#pragma unroll
    for (unsigned local = 0; local < V::LOCAL; ++local)
#pragma unroll
      for (unsigned stripe = 0; stripe < V::STRIPES; ++stripe) {
        constexpr unsigned stripes = V::STRIPES;
        result.value[(row * V::LOCAL + local) * stripes + stripe] = load_vector(
            bases.value[local] + (token + row) * VECTORS + stripe * 32 + lane);
      }
  return result;
}

template<unsigned GROUP, unsigned VECTORS, unsigned ROWS>
__device__ __forceinline__ void store(WritebackArgs a, co::Tile tile,
    const Values<GROUP,VECTORS,ROWS>& values, co::Page& destination_page) {
  using V = Values<GROUP,VECTORS,ROWS>;
  const size_t token = co::token_index(a.dst_indices, tile.token, destination_page);
  auto* destination = reinterpret_cast<uint4*>(tile.kv ? a.dst_v : a.dst_k)
      + (token * a.layers + tile.layer) * VECTORS;
  const unsigned warp = threadIdx.x / 32, lane = threadIdx.x % 32;
#pragma unroll
  for (unsigned row = 0; row < ROWS; ++row)
#pragma unroll
    for (unsigned local = 0; local < V::LOCAL; ++local)
#pragma unroll
      for (unsigned stripe = 0; stripe < V::STRIPES; ++stripe) {
        const unsigned offset = (row * GROUP + warp + local * co::WARPS) * VECTORS
            + stripe * 32 + lane;
        co::store_vector(destination + offset,
            values.value[(row * V::LOCAL + local) * V::STRIPES + stripe]);
      }
}

template<unsigned GROUP, unsigned VECTORS, unsigned ROWS>
__device__ __forceinline__ void run(WritebackArgs a) {
  co::Tile tile = co::decode(a, blockIdx.x);
  const unsigned stride = gridDim.x / (2 * (a.layers / GROUP)) * ROWS;
  const unsigned end = a.pages * 64;
  if (tile.token >= end) return;
  const auto bases = co::bases<GROUP,false>(a, tile);
  co::Page source_page, destination_page;
  auto current = load<GROUP,VECTORS,ROWS>(a, tile, bases, source_page);
  for (; tile.token < end; tile.token += stride) {
    auto next = tile;
    next.token += stride;
    Values<GROUP,VECTORS,ROWS> prefetched{};
    if (next.token < end)
      prefetched = load<GROUP,VECTORS,ROWS>(a, next, bases, source_page);
    store<GROUP,VECTORS,ROWS>(a, tile, current, destination_page);
    current = prefetched;
  }
}

__device__ __forceinline__ void dispatch(WritebackArgs a) {
  if (blockDim.x != co::THREADS || a.width > 1024 || !co::supported(a,gridDim.x)) {
    co::fallback(a);
    return;
  }
  if (a.width == 256) {
    if (a.layers == 16) run<16,32,2>(a);
    else run<32,32,1>(a);
  } else if (a.width == 512) run<16,64,1>(a);
  else run<8,128,1>(a);
}
} // namespace hicache_private

extern "C" __global__ void direct_private_rows(WritebackArgs a) {
  hicache_private::dispatch(a);
}
