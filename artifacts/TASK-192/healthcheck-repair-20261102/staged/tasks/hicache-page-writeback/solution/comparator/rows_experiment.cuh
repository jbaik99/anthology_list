// Author-only experiment. Not packaged by solution/reference/run.py.
#include "subwarp.cuh"

namespace hicache_subwarp {
// A subgroup owns one token-layer row, exposing all layers of short requests
// concurrently. Unlike the flat vector control, the subgroup resolves the
// mapping and layer pointers once for a complete row.
template<unsigned LANES, unsigned WIDTH>
__device__ __forceinline__ void copy_rows(WritebackArgs a) {
  const unsigned vectors = (WIDTH ? WIDTH : a.width) / 8;
  const unsigned group = (blockIdx.x * blockDim.x + threadIdx.x) / LANES;
  const unsigned groups = gridDim.x * blockDim.x / LANES;
  const unsigned rows = a.pages * 64 * a.layers;
  for (unsigned item = group; item < rows; item += groups) {
    const unsigned layer = item % a.layers;
    const unsigned token = item / a.layers;
    const size_t src = size_t(a.src_indices[token]) * vectors;
    const size_t dst = (size_t(a.dst_indices[token]) * a.layers + layer) * vectors;
    row<LANES, WIDTH>(reinterpret_cast<const uint4*>(a.src_k_layers[layer]) + src,
                      reinterpret_cast<const uint4*>(a.src_v_layers[layer]) + src,
                      reinterpret_cast<uint4*>(a.dst_k) + dst,
                      reinterpret_cast<uint4*>(a.dst_v) + dst, a.width);
  }
}

template<unsigned LANES>
__device__ __forceinline__ void dispatch_rows(WritebackArgs a) {
  switch (a.width) {
    case 256: copy_rows<LANES, 256>(a); break;
    case 512: copy_rows<LANES, 512>(a); break;
    case 1024: copy_rows<LANES, 1024>(a); break;
    case 2048: copy_rows<LANES, 2048>(a); break;
    default: copy_rows<LANES, 0>(a); break;
  }
}
}  // namespace hicache_subwarp

extern "C" __global__ void direct_rows8(WritebackArgs a) {
  hicache_subwarp::dispatch_rows<8>(a);
}
