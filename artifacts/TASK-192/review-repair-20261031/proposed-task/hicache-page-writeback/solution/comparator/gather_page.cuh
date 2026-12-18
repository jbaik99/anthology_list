// Author candidate using the original request-order staged ABI.
// Compile after warp_vector.cuh, which supplies vector loads/stores.
// Each CTA reuses a source-page mapping and layer bases for all 64 tokens.
#include "writeback_abi.cuh"

namespace hicache_page_gather {
template<unsigned L, unsigned WIDTH>
__device__ __forceinline__ void copy(WritebackArgs a) {
  const unsigned layers = L ? L : a.layers;
  const unsigned vectors = (WIDTH ? WIDTH : a.width) / 8;
  const unsigned page_vectors = 64 * vectors;
  for (unsigned tile = blockIdx.x; tile < layers * a.chunk_pages; tile += gridDim.x) {
    // Group source pages by layer while preserving request order in scratch.
    const unsigned layer = tile / a.chunk_pages;
    const unsigned page = tile % a.chunk_pages;
    const unsigned first_token = unsigned(a.src_indices[(a.first_page + page) * 64]);
    const auto* k = reinterpret_cast<const uint4*>(a.src_k_layers[layer]) + first_token * vectors;
    const auto* v = reinterpret_cast<const uint4*>(a.src_v_layers[layer]) + first_token * vectors;
    auto* out_k = reinterpret_cast<uint4*>(a.scratch_k) + (page * 64 * layers + layer) * vectors;
    auto* out_v = reinterpret_cast<uint4*>(a.scratch_v) + (page * 64 * layers + layer) * vectors;
    for (unsigned start = threadIdx.x; start < page_vectors; start += 4 * blockDim.x) {
      uint4 values_k[4], values_v[4];
#pragma unroll
      for (unsigned i = 0; i < 4; ++i) {
        const unsigned offset = start + i * blockDim.x;
        if (offset < page_vectors) {
          values_k[i] = hicache_warp::read_vector(k + offset);
          values_v[i] = hicache_warp::read_vector(v + offset);
        }
      }
#pragma unroll
      for (unsigned i = 0; i < 4; ++i) {
        const unsigned offset = start + i * blockDim.x;
        if (offset < page_vectors) {
          const unsigned destination = (offset / vectors) * layers * vectors + offset % vectors;
          hicache_warp::write_vector<false>(out_k + destination, values_k[i]);
          hicache_warp::write_vector<false>(out_v + destination, values_v[i]);
        }
      }
    }
  }
}

template<unsigned L>
__device__ __forceinline__ void width_dispatch(WritebackArgs a) {
  switch (a.width) {
    case 256: copy<L, 256>(a); break;
    case 512: copy<L, 512>(a); break;
    case 1024: copy<L, 1024>(a); break;
    case 2048: copy<L, 2048>(a); break;
    default: copy<L, 0>(a); break;
  }
}
}  // namespace hicache_page_gather

extern "C" __global__ void gather_page_reuse(WritebackArgs a) {
  switch (a.layers) {
    case 16: hicache_page_gather::width_dispatch<16>(a); break;
    case 32: hicache_page_gather::width_dispatch<32>(a); break;
    case 64: hicache_page_gather::width_dispatch<64>(a); break;
    default: hicache_page_gather::width_dispatch<0>(a); break;
  }
}
