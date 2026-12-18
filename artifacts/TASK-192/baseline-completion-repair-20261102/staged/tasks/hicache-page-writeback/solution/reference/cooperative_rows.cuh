// Assemble host-order tiles in two shared buffers. Host writes use SM stores;
// bulk copies, where useful, read only local GPU input into shared memory.
#pragma once
#include "writeback_abi.cuh"

namespace hicache_cooperative {
constexpr unsigned TILE = 1024;  // uint4 elements: 16 KiB per buffer.
constexpr unsigned WARPS = 4;
constexpr unsigned THREADS = 32 * WARPS;
struct alignas(16) Storage {
  uint4 bytes[2][TILE];
  unsigned long long barrier[2];
};
struct Shape { unsigned group, rows, vectors; };
struct Tile { unsigned kv, layer, token; };
struct Page { unsigned index = ~0U; size_t token = 0; };

__device__ __forceinline__ Shape shape(WritebackArgs a) {
  const unsigned vectors = a.width / 8;
  unsigned group = 1;
  while (group < 32 && 2 * group <= a.layers && 2 * group * vectors <= TILE)
    group *= 2;
  while (a.layers % group) group /= 2;
  unsigned rows = group == a.layers ? TILE / (group * vectors) : 1;
  if (rows > 64) rows = 64;
  return {group, rows, vectors};
}
__device__ __forceinline__ bool supported(WritebackArgs a, unsigned blocks) {
  if (!(a.layers == 16 || a.layers == 32 || a.layers == 64) ||
      !(a.width == 256 || a.width == 512 || a.width == 1024 || a.width == 2048))
    return false;
  const Shape s = shape(a);
  return blocks % (2 * (a.layers / s.group)) == 0 && 64 % s.rows == 0;
}
__device__ __forceinline__ unsigned tile_count(WritebackArgs a) {
  const Shape s = shape(a);
  return 2 * a.pages * (64 / s.rows) * (a.layers / s.group);
}
__device__ __forceinline__ Tile decode(WritebackArgs a, unsigned index) {
  const Shape s = shape(a);
  const unsigned groups = a.layers / s.group;
  Tile tile{};
  tile.layer = (index % groups) * s.group;
  index /= groups;
  tile.kv = index & 1;
  tile.token = (index >> 1) * s.rows;
  return tile;
}
__device__ __forceinline__ size_t token_index(const int64_t* indices, unsigned token, Page& page) {
  if (page.index != token / 64) {
    page.index = token / 64;
    page.token = size_t(indices[page.index * 64]);
  }
  return page.token + token % 64;
}

template<unsigned GROUP, bool BULK> struct Bases {
  const uint4* value[BULK ? GROUP : (GROUP + WARPS - 1) / WARPS];
};
template<unsigned GROUP, bool BULK>
__device__ __forceinline__ Bases<GROUP, BULK> bases(WritebackArgs a, Tile tile) {
  Bases<GROUP, BULK> result{};
  if constexpr (BULK) if (threadIdx.x != 0) return result;
  const auto* pointers = tile.kv ? a.src_v_layers : a.src_k_layers;
  constexpr unsigned step = BULK ? 1 : WARPS;
  const unsigned first = BULK ? 0 : threadIdx.x / 32;
#pragma unroll
  for (unsigned i = 0; i < (GROUP + step - 1) / step; ++i)
    if (first + i * step < GROUP)
      result.value[i] = reinterpret_cast<const uint4*>(pointers[tile.layer + first + i * step]);
  return result;
}

template<unsigned GROUP, unsigned VECTORS, unsigned ROWS, bool BULK>
__device__ __forceinline__ void fill(WritebackArgs a, Tile tile, uint4* buffer,
                                    unsigned long long* barrier,
                                    const Bases<GROUP, BULK>& input, Page& page) {
  const size_t first_token = token_index(a.src_indices, tile.token, page);
  if constexpr (BULK) {
    if (threadIdx.x != 0) return;
#if defined(__CUDA_ARCH__)
    const unsigned bar = unsigned(__cvta_generic_to_shared(barrier));
    asm volatile("mbarrier.arrive.expect_tx.shared::cta.b64 _, [%0], %1;" ::
                 "r"(bar), "r"(ROWS * GROUP * VECTORS * 16) : "memory");
#endif
#pragma unroll
    for (unsigned row = 0; row < ROWS; ++row) {
#pragma unroll
      for (unsigned layer = 0; layer < GROUP; ++layer) {
        uint4* target = buffer + (row * GROUP + layer) * VECTORS;
        const uint4* source = input.value[layer] + (first_token + row) * VECTORS;
#if defined(__CUDA_ARCH__)
        asm volatile("cp.async.bulk.shared::cta.global.mbarrier::complete_tx::bytes "
                     "[%0], [%1], %2, [%3];" ::
                     "r"(unsigned(__cvta_generic_to_shared(target))), "l"(source),
                     "r"(VECTORS * 16), "r"(bar) : "memory");
#else
        for (unsigned column = 0; column < VECTORS; ++column) target[column] = source[column];
#endif
      }
    }
  } else {
    const unsigned warp = threadIdx.x / 32, lane = threadIdx.x % 32;
    unsigned issued = 0;
#pragma unroll
    for (unsigned row = 0; row < ROWS; ++row) {
#pragma unroll
      for (unsigned local = 0; local < (GROUP + WARPS - 1) / WARPS; ++local) {
        const unsigned layer = warp + local * WARPS;
        if (layer >= GROUP) continue;
#pragma unroll
        for (unsigned stripe = 0; stripe < (VECTORS + 31) / 32; ++stripe) {
          const unsigned column = stripe * 32 + lane;
          if (column >= VECTORS) continue;
          uint4* target = buffer + (row * GROUP + layer) * VECTORS + column;
          const uint4* source = input.value[local] + (first_token + row) * VECTORS + column;
#if defined(__CUDA_ARCH__)
          asm volatile("cp.async.cg.shared.global [%0], [%1], 16;" ::
                       "r"(unsigned(__cvta_generic_to_shared(target))), "l"(source) : "memory");
          if (++issued % 8 == 0) asm volatile("cp.async.commit_group;" ::: "memory");
#else
          *target = *source;
#endif
        }
      }
    }
#if defined(__CUDA_ARCH__)
    if (issued % 8) asm volatile("cp.async.commit_group;" ::: "memory");
#else
    (void)issued; (void)barrier;
#endif
  }
}

__device__ __forceinline__ void store_vector(uint4* destination, uint4 value) {
#if defined(__CUDA_ARCH__)
  asm volatile("st.global.cg.v4.u32 [%0], {%1,%2,%3,%4};" ::
               "l"(destination), "r"(value.x), "r"(value.y),
               "r"(value.z), "r"(value.w) : "memory");
#else
  *destination = value;
#endif
}

template<unsigned GROUP, unsigned VECTORS, unsigned ROWS>
__device__ __forceinline__ void drain(WritebackArgs a, Tile tile, const uint4* buffer, Page& page) {
  const size_t first_token = token_index(a.dst_indices, tile.token, page);
  auto* destination = reinterpret_cast<uint4*>(tile.kv ? a.dst_v : a.dst_k);
  // Multiple rows are joined only when GROUP covers the entire layer axis.
  destination += (first_token * a.layers + tile.layer) * VECTORS;
  if constexpr (VECTORS * 16 > 2048) {
#pragma unroll
    for (unsigned i = threadIdx.x; i < ROWS * GROUP * VECTORS; i += THREADS)
      store_vector(destination + i, buffer[i]);
  } else {
    // Retain the input producer's ownership. Each warp still writes adjacent
    // 16-byte vectors, but no thread consumes another thread's shared bytes.
    const unsigned warp = threadIdx.x / 32, lane = threadIdx.x % 32;
#pragma unroll
    for (unsigned row = 0; row < ROWS; ++row) {
#pragma unroll
      for (unsigned local = 0; local < (GROUP + WARPS - 1) / WARPS; ++local) {
        const unsigned layer = warp + local * WARPS;
        if (layer >= GROUP) continue;
#pragma unroll
        for (unsigned stripe = 0; stripe < (VECTORS + 31) / 32; ++stripe) {
          const unsigned column = stripe * 32 + lane;
          if (column >= VECTORS) continue;
          const unsigned i = (row * GROUP + layer) * VECTORS + column;
          store_vector(destination + i, buffer[i]);
        }
      }
    }
  }
}

__device__ __forceinline__ void fallback(WritebackArgs a) {
  const size_t vectors = a.width / 8;
  const size_t count = size_t(a.pages) * 64 * a.layers * vectors;
  for (size_t i = size_t(blockIdx.x) * blockDim.x + threadIdx.x; i < count;
       i += size_t(gridDim.x) * blockDim.x) {
    const unsigned column = i % vectors, layer = i / vectors % a.layers;
    const unsigned token = i / vectors / a.layers;
    const size_t source = size_t(a.src_indices[token]) * vectors + column;
    const size_t destination = (size_t(a.dst_indices[token]) * a.layers + layer) * vectors + column;
    reinterpret_cast<uint4*>(a.dst_k)[destination] = reinterpret_cast<const uint4*>(a.src_k_layers[layer])[source];
    reinterpret_cast<uint4*>(a.dst_v)[destination] = reinterpret_cast<const uint4*>(a.src_v_layers[layer])[source];
  }
}

#if defined(__CUDA_ARCH__)
template<unsigned GROUP, unsigned VECTORS, unsigned ROWS>
__device__ __forceinline__ void run(WritebackArgs a, Storage& storage) {
  constexpr bool BULK = VECTORS * 16 > 2048;
  Tile tile = decode(a, blockIdx.x);
  const unsigned stride = gridDim.x / (2 * (a.layers / GROUP)) * ROWS;
  const unsigned end = a.pages * 64;
  if (tile.token >= end) return;
  const auto input = bases<GROUP, BULK>(a, tile);
  Page source_page, destination_page;
  unsigned phases = 0, slot = 0;
  if constexpr (BULK) {
    if (threadIdx.x == 0) {
      for (unsigned i = 0; i < 2; ++i)
        asm volatile("mbarrier.init.shared::cta.b64 [%0], 1;" ::
                     "r"(unsigned(__cvta_generic_to_shared(storage.barrier + i))) : "memory");
      asm volatile("fence.mbarrier_init.release.cluster;" ::: "memory");
    }
    __syncthreads();
  }
  fill<GROUP,VECTORS,ROWS,BULK>(a,tile,storage.bytes[slot],storage.barrier+slot,input,source_page);
  for (; tile.token < end; tile.token += stride, slot ^= 1) {
    if constexpr (BULK) {
      if (threadIdx.x == 0) {
        asm volatile("{ .reg .pred done; again: mbarrier.try_wait.parity.shared::cta.b64 "
                     "done, [%0], %1; @!done bra again; }" ::
                     "r"(unsigned(__cvta_generic_to_shared(storage.barrier+slot))),
                     "r"((phases >> slot) & 1U) : "memory");
        phases ^= 1U << slot;
      }
    } else {
      asm volatile("cp.async.wait_group 0;" ::: "memory");
    }
    // cp.async.wait_group makes the issuing thread's bytes visible. The
    // non-bulk drain now reads those same bytes; bulk input still crosses
    // threads and requires publication to the CTA.
    if constexpr (BULK) __syncthreads();
    Tile next = tile;
    next.token += stride;
    if (next.token < end)
      fill<GROUP,VECTORS,ROWS,BULK>(a,next,storage.bytes[slot^1],storage.barrier+(slot^1),input,source_page);
    drain<GROUP,VECTORS,ROWS>(a,tile,storage.bytes[slot],destination_page);
    // Private producer/consumer ownership also makes non-bulk buffer reuse
    // independent of other threads' progress.
    if constexpr (BULK) __syncthreads();
  }
  // Ordinary global stores complete through kernel completion and the existing
  // trusted context synchronization. No device-provided timestamp is used.
}
__device__ __forceinline__ void dispatch(WritebackArgs a, Storage& storage) {
  // Only five tile layouts are needed for the declared width/layer range.
  // Avoid emitting unused fully unrolled generic variants into the hot entry.
  if (a.width == 256) {
    if (a.layers == 16) run<16,32,2>(a,storage);
    else run<32,32,1>(a,storage);
  } else if (a.width == 512) run<16,64,1>(a,storage);
  else if (a.width == 1024) run<8,128,1>(a,storage);
  else run<4,256,1>(a,storage);
}
#endif
} // namespace hicache_cooperative
