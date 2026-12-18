// Local, unmeasured alternative to the measured 2-layer transpose kernel.
// Gather layer segments directly into their final one-token host-row order.
// PTX bulk-copy/mbarrier semantics follow NVIDIA's SM90 ISA documentation.
#pragma once
#include "writeback_abi.cuh"

namespace hicache_host_rows {
constexpr unsigned TILE_VECTORS = 512;
constexpr unsigned BUFFER_COUNT = 3;
struct Tile { unsigned kv, layer, layers, token, vectors; };

__device__ __forceinline__ unsigned log2_power(unsigned value) {
#if defined(__CUDA_ARCH__)
  return __ffs(value) - 1;
#else
  return __builtin_ctz(value);
#endif
}

__device__ __forceinline__ unsigned layers_per_tile(unsigned width) {
  const unsigned vectors = width / 8;
  unsigned group = 1;
  while (group < 16 && 2 * group * vectors <= TILE_VECTORS) group *= 2;
  return group;
}

__device__ __forceinline__ unsigned tile_count(WritebackArgs a) {
  const unsigned group = layers_per_tile(a.width);
  return 2 * a.pages * 64 * ((a.layers + group - 1) >> log2_power(group));
}

__device__ __forceinline__ Tile decode(WritebackArgs a, unsigned index) {
  const unsigned group = layers_per_tile(a.width);
  const unsigned groups = (a.layers + group - 1) >> log2_power(group);
  unsigned layer_group;
  if ((groups & (groups - 1)) == 0) {
    layer_group = index & (groups - 1);
    index >>= log2_power(groups);
  } else {
    layer_group = index % groups;
    index /= groups;
  }
  Tile t{};
  t.layer = layer_group * group;
  t.layers = a.layers - t.layer < group ? a.layers - t.layer : group;
  t.kv = index & 1;
  t.token = index >> 1;
  t.vectors = a.width / 8;
  return t;
}

__device__ __forceinline__ size_t source_token_offset(WritebackArgs a, Tile t) {
  return size_t(a.src_indices[t.token]) * t.vectors;
}

__device__ __forceinline__ const uint4* source_at_offset(WritebackArgs a, Tile t,
                                                       unsigned layer, size_t offset) {
  const auto* table = t.kv ? a.src_v_layers : a.src_k_layers;
  return reinterpret_cast<const uint4*>(table[t.layer + layer]) + offset;
}

__device__ __forceinline__ const uint4* source(WritebackArgs a, Tile t, unsigned layer) {
  return source_at_offset(a, t, layer, source_token_offset(a, t));
}

__device__ __forceinline__ uint4* destination(WritebackArgs a, Tile t) {
  auto* base = reinterpret_cast<uint4*>(t.kv ? a.dst_v : a.dst_k);
  return base + (size_t(a.dst_indices[t.token]) * a.layers + t.layer) * t.vectors;
}

__device__ __forceinline__ unsigned next_slot(unsigned slot) {
  return slot == 2 ? 0 : slot + 1;
}
__device__ __forceinline__ unsigned prefetch_slot(unsigned slot) {
  return slot == 0 ? 2 : slot - 1;
}

#if defined(__CUDA_ARCH__)
__device__ __forceinline__ unsigned shared_address(const void* p) {
  return static_cast<unsigned>(__cvta_generic_to_shared(p));
}

__device__ __forceinline__ void prefetch(WritebackArgs a, Tile t, uint4* buffer,
                                         unsigned long long* barrier) {
  const unsigned bar = shared_address(barrier);
  const unsigned bytes = t.layers * t.vectors * 16;
  // Every layer segment belongs to the same immutable source token. Keep its
  // offset outside the DMA loop so the asm memory clobber cannot force a fresh
  // index-table load and offset multiplication for each segment.
  const size_t token_offset = source_token_offset(a, t);
  asm volatile("mbarrier.arrive.expect_tx.shared::cta.b64 _, [%0], %1;" ::
               "r"(bar), "r"(bytes) : "memory");
  for (unsigned layer = 0; layer < t.layers; ++layer) {
    const unsigned dst = shared_address(buffer + layer * t.vectors);
    const unsigned count = t.vectors * 16;
    asm volatile("cp.async.bulk.shared::cta.global.mbarrier::complete_tx::bytes "
                 "[%0], [%1], %2, [%3];" ::
                 "r"(dst), "l"(source_at_offset(a, t, layer, token_offset)),
                 "r"(count), "r"(bar) : "memory");
  }
}

__device__ __forceinline__ void wait(unsigned long long* barrier, unsigned phase) {
  asm volatile("{ .reg .pred done;\n"
               "again: mbarrier.try_wait.parity.shared::cta.b64 done, [%0], %1;\n"
               "@!done bra again; }" :: "r"(shared_address(barrier)), "r"(phase) : "memory");
}

__device__ __forceinline__ void flush(WritebackArgs a, Tile t, const uint4* buffer) {
  const unsigned bytes = t.layers * t.vectors * 16;
  asm volatile("cp.async.bulk.global.shared::cta.bulk_group [%0], [%1], %2;" ::
               "l"(destination(a, t)), "r"(shared_address(buffer)), "r"(bytes) : "memory");
  asm volatile("cp.async.bulk.commit_group;" ::: "memory");
}
#endif
} // namespace hicache_host_rows

#if defined(__CUDA_ARCH__)
extern "C" __global__ void direct_tma_rows(WritebackArgs a) {
  using namespace hicache_host_rows;
  // Preserve a generic wide-row path beyond the task's declared width range.
  if (a.width > 4096) {
    const size_t vectors = a.width / 8;
    const size_t count = size_t(a.pages) * 64 * a.layers * vectors;
    for (size_t i = size_t(blockIdx.x) * blockDim.x + threadIdx.x; i < count;
         i += size_t(gridDim.x) * blockDim.x) {
      const unsigned vec = i % vectors, layer = (i / vectors) % a.layers;
      const unsigned token = i / vectors / a.layers;
      const size_t src = size_t(a.src_indices[token]) * vectors + vec;
      const size_t dst = (size_t(a.dst_indices[token]) * a.layers + layer) * vectors + vec;
      reinterpret_cast<uint4*>(a.dst_k)[dst] = reinterpret_cast<const uint4*>(a.src_k_layers[layer])[src];
      reinterpret_cast<uint4*>(a.dst_v)[dst] = reinterpret_cast<const uint4*>(a.src_v_layers[layer])[src];
    }
    return;
  }
  // Only the DMA leader uses shared memory; no cooperative transpose remains.
  if (threadIdx.x != 0) return;
  const unsigned count = tile_count(a);
  if (blockIdx.x >= count) return;
  __shared__ __align__(16) uint4 buffer[BUFFER_COUNT][TILE_VECTORS];
  __shared__ __align__(8) unsigned long long barrier[BUFFER_COUNT];
  for (unsigned slot = 0; slot < BUFFER_COUNT; ++slot)
    asm volatile("mbarrier.init.shared::cta.b64 [%0], 1;" ::
                 "r"(shared_address(barrier + slot)) : "memory");
  asm volatile("fence.mbarrier_init.release.cluster;" ::: "memory");
  for (unsigned slot = 0; slot < 2; ++slot) {
    const unsigned index = blockIdx.x + slot * gridDim.x;
    if (index < count) prefetch(a, decode(a, index), buffer[slot], barrier + slot);
  }
  unsigned slot = 0, phases = 0;
  for (unsigned index = blockIdx.x; index < count; index += gridDim.x) {
    const Tile tile = decode(a, index);
    wait(barrier + slot, (phases >> slot) & 1);
    phases ^= 1U << slot;
    asm volatile("fence.proxy.async.shared::cta;" ::: "memory");
    flush(a, tile, buffer[slot]);
    // The next prefetch reuses the PREVIOUS output's buffer. With the current
    // write committed, wait_group 1 completes that older write before reuse.
    // The third buffer retains two prefetched inputs without a shared transpose.
    asm volatile("cp.async.bulk.wait_group 1;" ::: "memory");
    const unsigned next = index + 2 * gridDim.x;
    const unsigned reuse = prefetch_slot(slot);
    if (next < count) prefetch(a, decode(a, next), buffer[reuse], barrier + reuse);
    slot = next_slot(slot);
  }
  asm volatile("cp.async.bulk.wait_group 0;" ::: "memory");
}
#endif
