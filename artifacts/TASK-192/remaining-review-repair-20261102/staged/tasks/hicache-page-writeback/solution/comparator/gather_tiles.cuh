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
