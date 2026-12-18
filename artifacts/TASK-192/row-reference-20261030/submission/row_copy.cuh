// Independent work decomposition for the fixed WritebackArgs ABI.
// A subgroup owns a token/layer row; adjacent subgroups write adjacent layers.
// See summary.md for the difference from the historical token-owned kernel.
#pragma once
#include "subwarp.cuh"

namespace hicache_rows {
template<unsigned LAYERS, unsigned WIDTH>
__device__ __forceinline__ void copy(WritebackArgs a) {
  constexpr unsigned LANES = 16;
  const unsigned layers = LAYERS ? LAYERS : a.layers;
  const unsigned vectors = (WIDTH ? WIDTH : a.width) / 8;
  const unsigned group = (blockIdx.x * blockDim.x + threadIdx.x) / LANES;
  const unsigned groups = gridDim.x * blockDim.x / LANES;
  const unsigned rows = a.pages * 64 * layers;
  if (group >= rows) return;

  if (groups % layers == 0) {
    // With the fixed launch each subgroup keeps its layer for every stride.
    // Hoist the layer table loads and layer-dependent destination offset.
    const unsigned layer = group % layers;
    const auto* k = reinterpret_cast<const uint4*>(a.src_k_layers[layer]);
    const auto* v = reinterpret_cast<const uint4*>(a.src_v_layers[layer]);
    auto* out_k = reinterpret_cast<uint4*>(a.dst_k) + layer * vectors;
    auto* out_v = reinterpret_cast<uint4*>(a.dst_v) + layer * vectors;
    const unsigned stride = groups / layers;
    for (unsigned token = group / layers; token < a.pages * 64; token += stride) {
      const size_t src = size_t(a.src_indices[token]) * vectors;
      const size_t dst = size_t(a.dst_indices[token]) * layers * vectors;
      hicache_subwarp::row<LANES, WIDTH>(k + src, v + src,
                                       out_k + dst, out_v + dst, a.width);
    }
  } else {
    // Preserve the same disjoint row ownership for generic L and grid sizes.
    for (unsigned item = group; item < rows; item += groups) {
      const unsigned layer = item % layers;
      const unsigned token = item / layers;
      const size_t src = size_t(a.src_indices[token]) * vectors;
      const size_t dst = (size_t(a.dst_indices[token]) * layers + layer) * vectors;
      hicache_subwarp::row<LANES, WIDTH>(
          reinterpret_cast<const uint4*>(a.src_k_layers[layer]) + src,
          reinterpret_cast<const uint4*>(a.src_v_layers[layer]) + src,
          reinterpret_cast<uint4*>(a.dst_k) + dst,
          reinterpret_cast<uint4*>(a.dst_v) + dst, a.width);
    }
  }
}

template<unsigned LAYERS>
__device__ __forceinline__ void width(WritebackArgs a) {
  switch (a.width) {
    case 256: copy<LAYERS, 256>(a); break;
    case 512: copy<LAYERS, 512>(a); break;
    case 1024: copy<LAYERS, 1024>(a); break;
    case 2048: copy<LAYERS, 2048>(a); break;
    default: copy<LAYERS, 0>(a); break;
  }
}
}  // namespace hicache_rows

extern "C" __global__ void direct_layer_rows16(WritebackArgs a) {
  switch (a.layers) {
    case 16: hicache_rows::width<16>(a); break;
    case 32: hicache_rows::width<32>(a); break;
    case 64: hicache_rows::width<64>(a); break;
    default: hicache_rows::width<0>(a); break;
  }
}
