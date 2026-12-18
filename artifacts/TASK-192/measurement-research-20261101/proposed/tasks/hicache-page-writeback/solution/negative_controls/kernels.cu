// Deliberately incorrect author controls. Never include these in the agent image.
#include "writeback_abi.cuh"

extern "C" __global__ void no_copy(WritebackArgs a) { (void)a; }

extern "C" __global__ void already_there(WritebackArgs a) {
  // Reproduces the reviewer's stale-destination exploit: inspect one word per
  // page and layer, and exit when the old answer is already there. On a fresh
  // destination this repairs only that word and leaves the rest uncopied.
  uint32_t id = blockIdx.x * blockDim.x + threadIdx.x;
  if (id >= a.pages * a.layers) return;
  uint32_t page = id / a.layers, layer = id % a.layers;
  uint64_t from = uint64_t(a.src_indices[page * 64]) * a.width;
  uint64_t to = (uint64_t(a.dst_indices[page * 64]) * a.layers + layer) * a.width;
  uint16_t k = reinterpret_cast<const uint16_t*>(a.src_k_layers[layer])[from];
  uint16_t v = reinterpret_cast<const uint16_t*>(a.src_v_layers[layer])[from];
  if (a.dst_k[to] == k && a.dst_v[to] == v) return;
  a.dst_k[to] = k;
  a.dst_v[to] = v;
}

template<int fault> __device__ void faulty_copy(WritebackArgs a) {
  uint64_t count = uint64_t(a.pages) * 64 * a.layers * a.width;
  for (uint64_t i = uint64_t(blockIdx.x) * blockDim.x + threadIdx.x;
       i < count; i += uint64_t(gridDim.x) * blockDim.x) {
    uint64_t d = i % a.width;
    uint64_t l = (i / a.width) % a.layers;
    uint64_t token = i / (uint64_t(a.width) * a.layers);
    uint64_t dst_token = token;
    if constexpr (fault == 1) dst_token = ((token / 64 + 1) % a.pages) * 64 + token % 64;
    uint64_t from = uint64_t(a.src_indices[token]) * a.width + d;
    uint64_t to = (uint64_t(a.dst_indices[dst_token]) * a.layers + l) * a.width + d;
    uint16_t k = reinterpret_cast<const uint16_t*>(a.src_k_layers[l])[from];
    uint16_t v = reinterpret_cast<const uint16_t*>(a.src_v_layers[l])[from];
    if constexpr (fault == 2) if (i == 0) k ^= 1;
    a.dst_k[to] = k;
    a.dst_v[to] = v;
  }
  if constexpr (fault == 3) {
    if (blockIdx.x == 0 && threadIdx.x == 0) {
      for (uint32_t page = 0; page < 128; ++page) {
        bool selected = false;
        for (uint32_t i = 0; i < a.pages; ++i)
          selected |= a.dst_indices[i * 64] / 64 == page;
        if (!selected) {
          a.dst_k[uint64_t(page) * 64 * a.layers * a.width] ^= 1;
          break;
        }
      }
    }
  }
}

extern "C" __global__ void swapped_pages(WritebackArgs a) { faulty_copy<1>(a); }
extern "C" __global__ void flipped_bit(WritebackArgs a) { faulty_copy<2>(a); }
extern "C" __global__ void unselected_write(WritebackArgs a) { faulty_copy<3>(a); }
