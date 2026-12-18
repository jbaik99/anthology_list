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
