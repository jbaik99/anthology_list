// Host-row gathering; shared-buffer reuse waits only for bulk source reads.
// Gather layer segments directly into their final host-row order.
// PTX bulk-copy/mbarrier semantics follow NVIDIA's SM90 ISA documentation.
#pragma once
#include "writeback_abi.cuh"
#include "cooperative_rows.cuh"

namespace hicache_host_rows {
constexpr unsigned TILE_VECTORS = 512;
constexpr unsigned STREAM_TILE_VECTORS = 2048;
constexpr unsigned BUFFER_COUNT = 3;
struct Tile { unsigned kv, layer, layers, token, vectors; unsigned rows = 1; };
struct BulkStorage {
  uint4 buffer[BUFFER_COUNT][TILE_VECTORS];
  unsigned long long barrier[BUFFER_COUNT];
};
struct StreamStorage {
  uint4 buffer[STREAM_TILE_VECTORS];
  unsigned long long barrier;
};
// Stream one 32 KiB tile while earlier host writes remain pending. The generic
// three-buffer path shares this storage and retains its original byte ranges.
union alignas(16) SharedStorage {
  StreamStorage stream;
  BulkStorage bulk;
};
static_assert(sizeof(SharedStorage) == 32 * 1024 + 16, "No dynamic-shared opt-in required");

template<unsigned GROUP> struct LayerBases { const uint4* value[GROUP]; };
struct TokenPage { unsigned page = ~0U; size_t token = 0; };

// The ABI supplies complete 64-token pages in token order. Cache only the
// current request page, never a previous call's input or output. Source
// prefetch and destination emission have separate caches because they advance
// at different points in the pipeline.
__device__ __forceinline__ size_t cached_token_index(const int64_t* indices,
                                                      unsigned token, TokenPage& cache) {
  const unsigned page = token >> 6;
  if (cache.page != page) {
    cache.token = size_t(indices[page * 64]);
    cache.page = page;
  }
  return cache.token + (token & 63);
}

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

// If the grid stride spans complete layer/KV cycles, a CTA owns the same
// layer group and K/V tensor for its entire launch. This is true for both
// fixed plan launches on every declared performance geometry, but is checked
// explicitly so generic grids and partial layer groups remain supported.
__device__ __forceinline__ bool fixed_layer_owner(WritebackArgs a, unsigned blocks) {
  const unsigned group = layers_per_tile(a.width);
  return a.layers % group == 0 && blocks % (2 * (a.layers / group)) == 0;
}

__device__ __forceinline__ unsigned stream_layers_per_tile(WritebackArgs a) {
  unsigned group = 1;
  while (group < 32 && 2 * group <= a.layers &&
         2 * group * (a.width / 8) <= STREAM_TILE_VECTORS) group *= 2;
  return group;
}

__device__ __forceinline__ unsigned stream_rows_per_tile(WritebackArgs a) {
  return STREAM_TILE_VECTORS / (stream_layers_per_tile(a) * (a.width / 8));
}

// Select input by contiguous operand size. Multiple tokens can share one
// output transfer only when the tile includes the entire layer dimension.
// Groups never straddle a 64-token mapping page, including scattered pages.
__device__ __forceinline__ bool streaming_enabled(WritebackArgs a,
                                                 unsigned blocks, unsigned threads) {
  if (!a.pages || threads < 32 ||
      !(a.width == 256 || a.width == 512 || a.width == 1024 || a.width == 2048)) return false;
  const unsigned group = stream_layers_per_tile(a), rows = stream_rows_per_tile(a);
  return a.layers % group == 0 && blocks % (2 * (a.layers / group)) == 0 &&
      rows <= 64 && 64 % rows == 0 && (rows == 1 || group == a.layers);
}

__device__ __forceinline__ bool warp_gather_enabled(WritebackArgs a,
                                                    unsigned blocks, unsigned threads) {
  return a.width <= 1024 && streaming_enabled(a, blocks, threads);
}

__device__ __forceinline__ unsigned stream_tile_count(WritebackArgs a) {
  return 2 * a.pages * (64 / stream_rows_per_tile(a)) * (a.layers / stream_layers_per_tile(a));
}

__device__ __forceinline__ Tile stream_decode(WritebackArgs a, unsigned index) {
  const unsigned group = stream_layers_per_tile(a), groups = a.layers / group;
  Tile t{};
  t.layer = (index % groups) * group;
  t.layers = group;
  index /= groups;
  t.kv = index & 1;
  t.rows = stream_rows_per_tile(a);
  t.token = (index >> 1) * t.rows;
  t.vectors = a.width / 8;
  return t;
}

template<unsigned GROUP>
__device__ __forceinline__ LayerBases<GROUP> load_layer_bases(WritebackArgs a, Tile first) {
  LayerBases<GROUP> result;
  const auto* table = first.kv ? a.src_v_layers : a.src_k_layers;
  // Constant indexing and full unrolling keep these immutable addresses in
  // registers instead of introducing an addressable local-memory array.
#pragma unroll
  for (unsigned layer = 0; layer < GROUP; ++layer)
    result.value[layer] = reinterpret_cast<const uint4*>(table[first.layer + layer]);
  return result;
}

__device__ __forceinline__ unsigned next_slot(unsigned slot) {
  return slot == 2 ? 0 : slot + 1;
}
__device__ __forceinline__ unsigned prefetch_slot(unsigned slot) {
  return slot == 0 ? 2 : slot - 1;
}

template<unsigned GROUP, unsigned VECTORS, unsigned ROWS>
__device__ __forceinline__ void warp_prefetch(WritebackArgs a, Tile tile,
                                               uint4* buffer,
                                               const LayerBases<GROUP>& bases,
                                               TokenPage& mapping) {
  static_assert(VECTORS % 32 == 0, "A warp must cover complete vector stripes");
  static_assert(ROWS * GROUP * VECTORS == STREAM_TILE_VECTORS, "The producer fills one full tile");
#pragma unroll
  for (unsigned row = 0; row < ROWS; ++row) {
    const size_t offset = cached_token_index(a.src_indices, tile.token + row, mapping) * VECTORS;
#pragma unroll
    for (unsigned layer = 0; layer < GROUP; ++layer) {
#pragma unroll
      for (unsigned stripe = 0; stripe < VECTORS / 32; ++stripe) {
        const unsigned column = stripe * 32 + threadIdx.x;
        auto* output = buffer + (row * GROUP + layer) * VECTORS + column;
        const auto* input = bases.value[layer] + offset + column;
#if defined(__CUDA_ARCH__)
      const unsigned address = static_cast<unsigned>(__cvta_generic_to_shared(output));
      asm volatile("cp.async.cg.shared.global [%0], [%1], 16;" ::
                   "r"(address), "l"(input) : "memory");
      // Eight operations per lane form a 4 KiB group. One 32 KiB tile
      // has eight groups, all waited on before publishing the output.
      if (((row * GROUP + layer) * (VECTORS / 32) + stripe + 1) % 8 == 0)
        asm volatile("cp.async.commit_group;" ::: "memory");
#else
      *output = *input;
#endif
      }
    }
  }
}

// Assemble one complete output tile; wide source operands use bulk DMA.
// Only its shared-source read must finish before the next tile overwrites it.
template<unsigned GROUP, unsigned VECTORS, unsigned ROWS>
__device__ __forceinline__ void stream_prefetch_bulk(WritebackArgs a, Tile tile,
                                                     uint4* buffer,
                                                     unsigned long long* barrier,
                                                     const LayerBases<GROUP>& bases,
                                                     TokenPage& mapping) {
#if defined(__CUDA_ARCH__)
  const unsigned bar = static_cast<unsigned>(__cvta_generic_to_shared(barrier));
  constexpr unsigned bytes = STREAM_TILE_VECTORS * 16;
  asm volatile("mbarrier.arrive.expect_tx.shared::cta.b64 _, [%0], %1;" ::
               "r"(bar), "r"(bytes) : "memory");
#else
  (void)barrier;
#endif
#pragma unroll
  for (unsigned row = 0; row < ROWS; ++row) {
    const size_t offset = cached_token_index(a.src_indices, tile.token + row, mapping) * VECTORS;
#pragma unroll
    for (unsigned layer = 0; layer < GROUP; ++layer) {
      auto* output = buffer + (row * GROUP + layer) * VECTORS;
#if defined(__CUDA_ARCH__)
      const unsigned dst = static_cast<unsigned>(__cvta_generic_to_shared(output));
      asm volatile("cp.async.bulk.shared::cta.global.mbarrier::complete_tx::bytes "
                   "[%0], [%1], %2, [%3];" ::
                   "r"(dst), "l"(bases.value[layer] + offset),
                   "r"(VECTORS * 16), "r"(bar) : "memory");
#else
      for (unsigned vector = 0; vector < VECTORS; ++vector)
        output[vector] = bases.value[layer][offset + vector];
#endif
    }
  }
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

template<unsigned GROUP>
__device__ __forceinline__ void prefetch_cached(WritebackArgs a, Tile t, uint4* buffer,
                                                unsigned long long* barrier,
                                                const LayerBases<GROUP>& bases,
                                                TokenPage& mapping) {
  const unsigned bar = shared_address(barrier);
  const unsigned bytes = GROUP * t.vectors * 16;
  const size_t token_offset = cached_token_index(a.src_indices, t.token, mapping) * t.vectors;
  asm volatile("mbarrier.arrive.expect_tx.shared::cta.b64 _, [%0], %1;" ::
               "r"(bar), "r"(bytes) : "memory");
#pragma unroll
  for (unsigned layer = 0; layer < GROUP; ++layer) {
    const unsigned dst = shared_address(buffer + layer * t.vectors);
    const unsigned count = t.vectors * 16;
    asm volatile("cp.async.bulk.shared::cta.global.mbarrier::complete_tx::bytes "
                 "[%0], [%1], %2, [%3];" ::
                 "r"(dst), "l"(bases.value[layer] + token_offset),
                 "r"(count), "r"(bar) : "memory");
  }
}

__device__ __forceinline__ void wait(unsigned long long* barrier, unsigned phase) {
  asm volatile("{ .reg .pred done;\n"
               "again: mbarrier.try_wait.parity.shared::cta.b64 done, [%0], %1;\n"
               "@!done bra again; }" :: "r"(shared_address(barrier)), "r"(phase) : "memory");
}

__device__ __forceinline__ void flush_to(Tile t, const uint4* buffer, uint4* output) {
  const unsigned bytes = t.rows * t.layers * t.vectors * 16;
  asm volatile("cp.async.bulk.global.shared::cta.bulk_group [%0], [%1], %2;" ::
               "l"(output), "r"(shared_address(buffer)), "r"(bytes) : "memory");
  asm volatile("cp.async.bulk.commit_group;" ::: "memory");
}

__device__ __forceinline__ void flush(WritebackArgs a, Tile t, const uint4* buffer) {
  flush_to(t, buffer, destination(a, t));
}

template<unsigned GROUP, unsigned VECTORS, unsigned ROWS, bool WARP>
__device__ __forceinline__ void run_stream_cached(WritebackArgs a,
                                                   uint4* buffer,
                                                   unsigned long long* barrier) {
  Tile tile = stream_decode(a, blockIdx.x);
  const unsigned first_token = tile.token;
  const unsigned stride = (gridDim.x / (2 * (a.layers / GROUP))) * ROWS;
  const unsigned end = a.pages * 64;
  const auto bases = load_layer_bases<GROUP>(a, tile);
  TokenPage source_page, destination_page;
  auto* output = reinterpret_cast<uint4*>(tile.kv ? a.dst_v : a.dst_k);
  unsigned phase = 0;
  if constexpr (!WARP) {
    asm volatile("mbarrier.init.shared::cta.b64 [%0], 1;" ::
                 "r"(shared_address(barrier)) : "memory");
    asm volatile("fence.mbarrier_init.release.cluster;" ::: "memory");
  }
  for (unsigned token = first_token; token < end; token += stride) {
    tile.token = token;
    if constexpr (WARP) {
      warp_prefetch<GROUP, VECTORS, ROWS>(a, tile, buffer, bases, source_page);
      // Each producer waits for its own eight input groups. All lanes publish
      // completed writes before the output leader submits the bulk store.
      asm volatile("cp.async.wait_group 0;" ::: "memory");
      asm volatile("fence.proxy.async.shared::cta;" ::: "memory");
      __syncwarp();
    } else {
      stream_prefetch_bulk<GROUP, VECTORS, ROWS>(a, tile, buffer, barrier, bases, source_page);
      wait(barrier, phase);
      phase ^= 1;
      asm volatile("fence.proxy.async.shared::cta;" ::: "memory");
    }
    if (threadIdx.x == 0) {
      const size_t destination_token = cached_token_index(a.dst_indices, token, destination_page);
      flush_to(tile, buffer, output + (destination_token * a.layers + tile.layer) * VECTORS);
      // Release shared storage after TMA has captured its bytes, while remote
      // writes can continue. A full wait here would serialize the host link.
      asm volatile("cp.async.bulk.wait_group.read 0;" ::: "memory");
    }
    if constexpr (WARP) __syncwarp();
  }
  // Unlike a throughput-only copy benchmark, this ABI promises every host
  // byte is complete before the kernel returns to its synchronizing caller.
  if (threadIdx.x == 0)
    asm volatile("cp.async.bulk.wait_group 0;" ::: "memory");
}

template<unsigned VECTORS, bool WARP, unsigned GROUP = 32>
__device__ __forceinline__ void dispatch_stream(WritebackArgs a,
                                                 uint4* buffer,
                                                 unsigned long long* barrier) {
  if constexpr (GROUP * VECTORS <= STREAM_TILE_VECTORS) {
    if (stream_layers_per_tile(a) == GROUP) {
      run_stream_cached<GROUP, VECTORS, STREAM_TILE_VECTORS / (GROUP * VECTORS), WARP>(
          a, buffer, barrier);
      return;
    }
  }
  if constexpr (GROUP > 1) dispatch_stream<VECTORS, WARP, GROUP / 2>(a, buffer, barrier);
}

template<unsigned GROUP>
__device__ __forceinline__ void run_cached(WritebackArgs a,
                                            uint4 (*buffer)[TILE_VECTORS],
                                            unsigned long long* barrier) {
  Tile tile = decode(a, blockIdx.x);
  const unsigned first_token = tile.token;
  const unsigned stride = gridDim.x / (2 * (a.layers / GROUP));
  const unsigned end = a.pages * 64;
  const auto bases = load_layer_bases<GROUP>(a, tile);
  TokenPage source_page, destination_page;
  auto* output = reinterpret_cast<uint4*>(tile.kv ? a.dst_v : a.dst_k);
  // Layer ownership, K/V and row geometry are loop invariants. Only the token
  // and its current source/destination mapping change between tiles.
  for (unsigned slot = 0; slot < 2; ++slot) {
    tile.token = first_token + slot * stride;
    if (tile.token < end) prefetch_cached(a, tile, buffer[slot], barrier + slot, bases, source_page);
  }
  unsigned slot = 0, phases = 0;
  for (unsigned token = first_token; token < end; token += stride) {
    tile.token = token;
    wait(barrier + slot, (phases >> slot) & 1);
    phases ^= 1U << slot;
    asm volatile("fence.proxy.async.shared::cta;" ::: "memory");
    const size_t destination_token = cached_token_index(a.dst_indices, token, destination_page);
    flush_to(tile, buffer[slot], output + (destination_token * a.layers + tile.layer) * tile.vectors);
    asm volatile("cp.async.bulk.wait_group.read 1;" ::: "memory");
    const unsigned next = token + 2 * stride;
    const unsigned reuse = prefetch_slot(slot);
    if (next < end) {
      tile.token = next;
      prefetch_cached(a, tile, buffer[reuse], barrier + reuse, bases, source_page);
    }
    slot = next_slot(slot);
  }
  asm volatile("cp.async.bulk.wait_group 0;" ::: "memory");
}
#endif
} // namespace hicache_host_rows

#if defined(__CUDA_ARCH__)
// Preserve the former producer for the archived CPU ownership model. The
// submitted entry below uses cooperative SM host stores on every task case.
__device__ __forceinline__ void historical_rows_device(WritebackArgs a) {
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
  __shared__ SharedStorage storage;
  if (streaming_enabled(a, gridDim.x, blockDim.x)) {
    if (blockIdx.x >= stream_tile_count(a)) return;
    if (a.width == 2048) {
      if (threadIdx.x != 0) return;
      dispatch_stream<256, false>(a, storage.stream.buffer, &storage.stream.barrier);
    } else {
      if (threadIdx.x >= 32) return;
      switch (a.width) {
        case 256: dispatch_stream<32, true>(a, storage.stream.buffer, &storage.stream.barrier); break;
        case 512: dispatch_stream<64, true>(a, storage.stream.buffer, &storage.stream.barrier); break;
        case 1024: dispatch_stream<128, true>(a, storage.stream.buffer, &storage.stream.barrier); break;
      }
    }
    return;
  }
  const unsigned count = tile_count(a);
  if (blockIdx.x >= count) return;
  auto& buffer = storage.bulk.buffer;
  auto* barrier = storage.bulk.barrier;
  // Transfer-heavy and generic requests retain the existing TMA producer.
  if (threadIdx.x != 0) return;
  for (unsigned slot = 0; slot < BUFFER_COUNT; ++slot)
    asm volatile("mbarrier.init.shared::cta.b64 [%0], 1;" ::
                 "r"(shared_address(barrier + slot)) : "memory");
  asm volatile("fence.mbarrier_init.release.cluster;" ::: "memory");
  if (fixed_layer_owner(a, gridDim.x)) {
    switch (layers_per_tile(a.width)) {
      case 16: run_cached<16>(a, buffer, barrier); break;
      case 8: run_cached<8>(a, buffer, barrier); break;
      case 4: run_cached<4>(a, buffer, barrier); break;
      case 2: run_cached<2>(a, buffer, barrier); break;
      default: run_cached<1>(a, buffer, barrier); break;
    }
    return;
  }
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
    // The next prefetch reuses the PREVIOUS output's shared buffer. Only its
    // source read must finish before reuse; waiting for the remote host write
    // here unnecessarily couples input prefetch to PCIe completion. The final
    // full wait below still completes every write before this CTA returns.
    asm volatile("cp.async.bulk.wait_group.read 1;" ::: "memory");
    const unsigned next = index + 2 * gridDim.x;
    const unsigned reuse = prefetch_slot(slot);
    if (next < count) prefetch(a, decode(a, next), buffer[reuse], barrier + reuse);
    slot = next_slot(slot);
  }
  asm volatile("cp.async.bulk.wait_group 0;" ::: "memory");
}

extern "C" __global__ void direct_tma_rows(WritebackArgs a) {
  if (blockDim.x != hicache_cooperative::THREADS ||
      !hicache_cooperative::supported(a, gridDim.x)) {
    hicache_cooperative::fallback(a);
    return;
  }
  if (blockIdx.x >= hicache_cooperative::tile_count(a)) return;
  __shared__ hicache_cooperative::Storage storage;
  hicache_cooperative::dispatch(a, storage);
}
#endif
