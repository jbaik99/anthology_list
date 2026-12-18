// Fixed SM90 reference: descriptor-free bulk load, shared transpose,
// then bulk stores to the supplied mapped-host destination. No host ABI change.
// PTX cp.async.bulk, mbarrier and async-proxy fence semantics: see TMA_NOTES.md.
#pragma once
#include "writeback_abi.cuh"

namespace hicache_tma {
constexpr unsigned TILE_VECTORS = 512;  // 8 KiB, two layers, one K or V.
constexpr unsigned LAYERS_PER_TILE = 2;

struct Tile {
  unsigned kv, layer, layers, token, tokens, vectors;
};

__device__ __forceinline__ unsigned log2_power(unsigned value) {
#if defined(__CUDA_ARCH__)
  return __ffs(value) - 1;
#else
  return __builtin_ctz(value);
#endif
}

__device__ __forceinline__ unsigned tokens_per_tile(unsigned width) {
  unsigned n = 1;
  while (n < 64 && (n * 2 * LAYERS_PER_TILE * (width / 8)) <= TILE_VECTORS) n *= 2;
  return n;
}

__device__ __forceinline__ unsigned tile_count(WritebackArgs a) {
  return 2 * ((a.layers + 1) / 2) * (64 >> log2_power(tokens_per_tile(a.width))) * a.pages;
}

__device__ __forceinline__ Tile decode(WritebackArgs a, unsigned index) {
  const unsigned tokens = tokens_per_tile(a.width);
  const unsigned slice_bits = 6 - log2_power(tokens);
  const unsigned slices = 1U << slice_bits;
  const unsigned layer_groups = (a.layers + 1) / 2;
  Tile t{};
  t.vectors = a.width / 8;
  t.tokens = tokens;
  // Adjacent CTAs cover adjacent layer pairs of the same token slice. Keeping
  // slices innermost would initially assign all CTAs to one layer pair at
  // wide rows, serializing layers and scattering writes across host rows.
  if ((layer_groups & (layer_groups - 1)) == 0) {
    t.layer = (index & (layer_groups - 1)) * 2;
    index >>= log2_power(layer_groups);
  } else {
    t.layer = (index % layer_groups) * 2;
    index /= layer_groups;
  }
  t.layers = a.layers - t.layer < 2 ? 1 : 2;
  const unsigned slice = index & (slices - 1);
  index >>= slice_bits;
  // Interleave K/V per page; no division by the runtime page count is needed.
  t.kv = index & 1;
  t.token = (index >> 1) * 64 + slice * tokens;
  return t;
}

// These helpers are also executed by the CPU index/guard test. Only CUDA
// instructions and CTA scheduling are replaced there, not the address mapping.
__device__ __forceinline__ const uint4* source(WritebackArgs a, Tile t, unsigned layer) {
  const auto* table = t.kv ? a.src_v_layers : a.src_k_layers;
  return reinterpret_cast<const uint4*>(table[t.layer + layer]) +
         size_t(a.src_indices[t.token]) * t.vectors;
}

__device__ __forceinline__ uint4* destination(WritebackArgs a, Tile t, unsigned token) {
  auto* base = reinterpret_cast<uint4*>(t.kv ? a.dst_v : a.dst_k);
  return base + (size_t(a.dst_indices[t.token + token]) * a.layers + t.layer) * t.vectors;
}

__device__ __forceinline__ void transpose(Tile t, const uint4* input, uint4* output) {
  const unsigned count = t.layers * t.tokens * t.vectors;
  for (unsigned i = threadIdx.x; i < count; i += blockDim.x) {
    const unsigned vec = i % t.vectors;
    const unsigned row = i / t.vectors;
    const unsigned layer = row % t.layers, token = row / t.layers;
    output[i] = input[(layer * t.tokens + token) * t.vectors + vec];
  }
}

#if defined(__CUDA_ARCH__)
__device__ __forceinline__ unsigned shared_address(const void* p) {
  return static_cast<unsigned>(__cvta_generic_to_shared(p));
}

__device__ __forceinline__ void prefetch(WritebackArgs a, Tile t, uint4* input,
                                           unsigned long long* barrier) {
  const unsigned bar = shared_address(barrier);
  const unsigned bytes = t.layers * t.tokens * t.vectors * 16;
  asm volatile("mbarrier.arrive.expect_tx.shared::cta.b64 _, [%0], %1;" ::
               "r"(bar), "r"(bytes) : "memory");
  for (unsigned l = 0; l < t.layers; ++l) {
    const unsigned dst = shared_address(input + l * t.tokens * t.vectors);
    const unsigned count = t.tokens * t.vectors * 16;
    asm volatile("cp.async.bulk.shared::cta.global.mbarrier::complete_tx::bytes "
                 "[%0], [%1], %2, [%3];" ::
                 "r"(dst), "l"(source(a, t, l)), "r"(count), "r"(bar) : "memory");
  }
}

__device__ __forceinline__ void wait(unsigned long long* barrier, unsigned phase) {
  asm volatile("{ .reg .pred done;\n"
               "again: mbarrier.try_wait.parity.shared::cta.b64 done, [%0], %1;\n"
               "@!done bra again; }" :: "r"(shared_address(barrier)), "r"(phase) : "memory");
}

__device__ __forceinline__ void flush(WritebackArgs a, Tile t, uint4* output) {
  for (unsigned token = 0; token < t.tokens; ++token) {
    const unsigned src = shared_address(output + token * t.layers * t.vectors);
    const unsigned bytes = t.layers * t.vectors * 16;
    asm volatile("cp.async.bulk.global.shared::cta.bulk_group [%0], [%1], %2;" ::
                 "l"(destination(a, t, token)), "r"(src), "r"(bytes) : "memory");
  }
  asm volatile("cp.async.bulk.commit_group;" ::: "memory");
}
#endif
}  // namespace hicache_tma

#if defined(__CUDA_ARCH__)
extern "C" __global__ void direct_tma_rows(WritebackArgs a) {
  using namespace hicache_tma;
  // Contract widths are multiples of 256 and at most 2048. The fallback keeps
  // this implementation correct for a generic wider row without an oversized tile.
  if (a.width > 2048) {
    const size_t count = size_t(a.pages) * 64 * a.layers * (a.width / 8);
    for (size_t i = size_t(blockIdx.x) * blockDim.x + threadIdx.x; i < count;
         i += size_t(gridDim.x) * blockDim.x) {
      const unsigned vec = i % (a.width / 8), layer = (i / (a.width / 8)) % a.layers;
      const unsigned token = i / (a.width / 8) / a.layers;
      const size_t s = size_t(a.src_indices[token]) * (a.width / 8) + vec;
      const size_t d = (size_t(a.dst_indices[token]) * a.layers + layer) * (a.width / 8) + vec;
      reinterpret_cast<uint4*>(a.dst_k)[d] = reinterpret_cast<const uint4*>(a.src_k_layers[layer])[s];
      reinterpret_cast<uint4*>(a.dst_v)[d] = reinterpret_cast<const uint4*>(a.src_v_layers[layer])[s];
    }
    return;
  }
  const unsigned count = tile_count(a);
  if (blockIdx.x >= count) return;
  __shared__ __align__(16) uint4 input[2][TILE_VECTORS];
  __shared__ __align__(16) uint4 output[2][TILE_VECTORS];
  __shared__ __align__(8) unsigned long long barrier[2];
  unsigned phase[2] = {0, 0};
  if (threadIdx.x == 0) {
    for (unsigned slot = 0; slot < 2; ++slot)
      asm volatile("mbarrier.init.shared::cta.b64 [%0], 1;" ::
                   "r"(shared_address(barrier + slot)) : "memory");
    asm volatile("fence.mbarrier_init.release.cluster;" ::: "memory");
    for (unsigned slot = 0; slot < 2; ++slot) {
      const unsigned index = blockIdx.x + slot * gridDim.x;
      if (index < count) prefetch(a, decode(a, index), input[slot], barrier + slot);
    }
  }
  unsigned iteration = 0;
  for (unsigned index = blockIdx.x; index < count; index += gridDim.x, ++iteration) {
    const unsigned slot = iteration & 1;
    const Tile tile = decode(a, index);
    if (threadIdx.x == 0) {
      // Before output[slot] is reused, at most the OTHER slot's write may remain.
      // Wait for full completion, not only shared-source consumption (.read).
      // The runtime then synchronizes the context for CPU-visible completion.
      asm volatile("cp.async.bulk.wait_group 1;" ::: "memory");
      wait(barrier + slot, phase[slot]);
      phase[slot] ^= 1;
    }
    __syncthreads();
    transpose(tile, input[slot], output[slot]);
    // Each producer publishes its generic shared stores to the async proxy.
    asm volatile("fence.proxy.async.shared::cta;" ::: "memory");
    __syncthreads();
    if (threadIdx.x == 0) {
      flush(a, tile, output[slot]);
      const unsigned next = index + 2 * gridDim.x;
      if (next < count) prefetch(a, decode(a, next), input[slot], barrier + slot);
    }
  }
  if (threadIdx.x == 0) asm volatile("cp.async.bulk.wait_group 0;" ::: "memory");
  __syncthreads();
}
#endif
