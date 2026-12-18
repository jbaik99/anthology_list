// Author comparison candidates; not installed in the agent image.
// Independently written for the existing WritebackArgs direct execution ABI.
// Design sources and unverified hypotheses are recorded in DIRECT_METHODS.md.
#ifndef HICACHE_DIRECT_METHODS_CUH
#define HICACHE_DIRECT_METHODS_CUH
#include "writeback_abi.cuh"
#if !defined(__CUDA_ARCH__)
#include <cstring>
#endif

namespace hicache_methods {
__device__ __forceinline__ uint4 load128(const uint4* p) {
#if defined(__CUDA_ARCH__)
  uint4 v;
  asm volatile("ld.global.cg.v4.u32 {%0,%1,%2,%3}, [%4];"
      : "=r"(v.x), "=r"(v.y), "=r"(v.z), "=r"(v.w) : "l"(p) : "memory");
  return v;
#else
  uint4 v; std::memcpy(&v, p, sizeof(v)); return v;
#endif
}
__device__ __forceinline__ void store128(uint4* p, uint4 v) {
#if defined(__CUDA_ARCH__)
  asm volatile("st.global.cg.v4.u32 [%0], {%1,%2,%3,%4};" :: "l"(p),
      "r"(v.x), "r"(v.y), "r"(v.z), "r"(v.w) : "memory");
#else
  std::memcpy(p, &v, sizeof(v));
#endif
}

// The contract guarantees full 64-token pages, preserving token order.
// Each CTA owns one K or V destination slice, across as many layers/tokens as
// fit. It derives offsets from the current request's page mapping, not seeds
// or mapping mode, and keeps multiple loads independent before host stores.
template<unsigned LAYERS, unsigned WIDTH, unsigned DEPTH>
__device__ __forceinline__ void stream(WritebackArgs a) {
  const unsigned layer_count = LAYERS ? LAYERS : a.layers;
  const unsigned vectors = (WIDTH ? WIDTH : a.width) / 8;
  const unsigned page_vectors = 64 * layer_count * vectors;
  const unsigned slice_vectors = blockDim.x * DEPTH;
  const unsigned slices = (page_vectors + slice_vectors - 1) / slice_vectors;
  if (!a.pages) return;
  // Assign a stable page/KV group to each CTA. Several CTAs can share a small
  // request's page; their slice strides are disjoint even for uneven grids.
  // Page mapping and the destination base are now reused across that page.
  const unsigned units = 2 * a.pages;
  const unsigned groups = units < gridDim.x ? units : gridDim.x;
  const unsigned group = blockIdx.x % groups;
  const unsigned first_slice = blockIdx.x / groups;
  const unsigned slice_stride = (gridDim.x + groups - 1 - group) / groups;
  for (unsigned unit = group; unit < units; unit += groups) {
    const unsigned kv = unit & 1;
    const unsigned page = unit / 2;
    const unsigned src_token = unsigned(a.src_indices[page * 64]);
    const unsigned dst_token = unsigned(a.dst_indices[page * 64]);
    const uint64_t* layers = kv ? a.src_v_layers : a.src_k_layers;
    uint4* destination = reinterpret_cast<uint4*>(kv ? a.dst_v : a.dst_k)
        + size_t(dst_token) * layer_count * vectors;
    for (unsigned slice = first_slice; slice < slices; slice += slice_stride) {
      uint4 values[DEPTH];
      #pragma unroll
      for (unsigned i = 0; i < DEPTH; ++i) {
        const unsigned offset = slice * slice_vectors + threadIdx.x + i * blockDim.x;
        if (offset < page_vectors) {
          const unsigned row = offset / vectors;
          const unsigned layer = row % layer_count;
          const unsigned token = row / layer_count;
          const auto* source = reinterpret_cast<const uint4*>(layers[layer]);
          values[i] = load128(source + size_t(src_token + token) * vectors + offset % vectors);
        }
      }
      #pragma unroll
      for (unsigned i = 0; i < DEPTH; ++i) {
        const unsigned offset = slice * slice_vectors + threadIdx.x + i * blockDim.x;
        if (offset < page_vectors) store128(destination + offset, values[i]);
      }
    }
  }
}

constexpr unsigned BUFFER_VECTORS = 1024;  // 16 KiB per buffer, two buffers.
struct Tile {
  unsigned kv, page, layer, token, tokens, layers, vectors;
};
template<unsigned LAYERS, unsigned WIDTH>
__device__ __forceinline__ unsigned token_tile(const WritebackArgs& a) {
  const unsigned vectors = (WIDTH ? WIDTH : a.width) / 8;
  const unsigned layer_count = LAYERS ? LAYERS : a.layers;
  const unsigned layers = layer_count < 4 ? layer_count : 4;
  const unsigned capacity = BUFFER_VECTORS / (layers * vectors);
  return capacity >= 8 ? 8 : capacity >= 4 ? 4 : capacity >= 2 ? 2 : 1;
}
template<unsigned LAYERS, unsigned WIDTH>
__device__ __forceinline__ unsigned tile_count(const WritebackArgs& a) {
  const unsigned layers = LAYERS ? LAYERS : a.layers;
  return 2 * a.pages * ((layers + 3) / 4) * (64 / token_tile<LAYERS, WIDTH>(a));
}
template<unsigned LAYERS, unsigned WIDTH>
__device__ __forceinline__ Tile decode(const WritebackArgs& a, unsigned index) {
  const unsigned layers = LAYERS ? LAYERS : a.layers;
  Tile t{};
  t.vectors = (WIDTH ? WIDTH : a.width) / 8;
  t.tokens = token_tile<LAYERS, WIDTH>(a);
  t.layers = layers < 4 ? layers : 4;
  t.kv = index & 1; index /= 2;
  t.layer = (index % ((layers + 3) / 4)) * 4; index /= (layers + 3) / 4;
  t.token = (index % (64 / t.tokens)) * t.tokens;
  t.page = index / (64 / t.tokens);
  return t;
}
__device__ __forceinline__ void async128(uint4* destination, const uint4* source) {
#if defined(__CUDA_ARCH__)
  const unsigned shared_address = unsigned(__cvta_generic_to_shared(destination));
  asm volatile("cp.async.cg.shared.global [%0], [%1], 16;" ::
      "r"(shared_address), "l"(source) : "memory");
#else
  std::memcpy(destination, source, sizeof(uint4));
#endif
}
// Read in layer-major order: consecutive lanes cover adjacent source bytes.
// Shared storage retains this order; the store phase transposes token/layer.
template<unsigned LAYERS, unsigned WIDTH>
__device__ __forceinline__ void fill(const WritebackArgs& a, Tile t, uint4* buffer) {
  const unsigned layers = LAYERS ? LAYERS : a.layers;
  const auto* pointers = t.kv ? a.src_v_layers : a.src_k_layers;
  const unsigned first_token = unsigned(a.src_indices[t.page * 64]) + t.token;
  for (unsigned i = threadIdx.x; i < t.layers * t.tokens * t.vectors; i += blockDim.x) {
    const unsigned local_layer = i / (t.tokens * t.vectors);
    if (t.layer + local_layer < layers) {
      const auto* source = reinterpret_cast<const uint4*>(pointers[t.layer + local_layer]);
      async128(buffer + i, source + size_t(first_token) * t.vectors + i % (t.tokens * t.vectors));
    }
  }
}
// Store in destination order, writing adjacent layers of each token together.
template<unsigned LAYERS, unsigned WIDTH>
__device__ __forceinline__ void drain(const WritebackArgs& a, Tile t, const uint4* buffer) {
  const unsigned layers = LAYERS ? LAYERS : a.layers;
  auto* destination = reinterpret_cast<uint4*>(t.kv ? a.dst_v : a.dst_k);
  const unsigned first_token = unsigned(a.dst_indices[t.page * 64]) + t.token;
  for (unsigned i = threadIdx.x; i < t.tokens * t.layers * t.vectors; i += blockDim.x) {
    const unsigned column = i % t.vectors;
    const unsigned row = i / t.vectors;
    const unsigned local_layer = row % t.layers;
    const unsigned token = row / t.layers;
    if (t.layer + local_layer < layers) {
      const size_t output = (size_t(first_token + token) * layers + t.layer + local_layer) * t.vectors + column;
      const unsigned input = (local_layer * t.tokens + token) * t.vectors + column;
      store128(destination + output, buffer[input]);
    }
  }
}

#if !defined(HICACHE_CPU_MODEL)
template<unsigned LAYERS, unsigned WIDTH>
__device__ __forceinline__ void pipeline(WritebackArgs a, uint4* shared) {
  const unsigned count = tile_count<LAYERS, WIDTH>(a);
  unsigned current = blockIdx.x, slot = 0;
  if (current >= count) return;  // Uniform for the whole CTA.
  fill<LAYERS, WIDTH>(a, decode<LAYERS, WIDTH>(a, current), shared);
  asm volatile("cp.async.commit_group;" ::: "memory");
  while (current < count) {
    asm volatile("cp.async.wait_group 0;" ::: "memory");
    __syncthreads();  // Each thread's copies complete before any consumer reads.
    const unsigned next = current + gridDim.x;
    if (next < count) {
      fill<LAYERS, WIDTH>(a, decode<LAYERS, WIDTH>(a, next), shared + (slot ^ 1) * BUFFER_VECTORS);
      asm volatile("cp.async.commit_group;" ::: "memory");
    }
    drain<LAYERS, WIDTH>(a, decode<LAYERS, WIDTH>(a, current), shared + slot * BUFFER_VECTORS);
    __syncthreads();  // No thread may overwrite a buffer still being read.
    current = next; slot ^= 1;
  }
  // Last issued copies were waited on above. The unchanged runtime's context
  // synchronization remains the CPU-visible completion boundary for stores.
}
#endif

template<unsigned LAYERS, unsigned DEPTH>
__device__ __forceinline__ void stream_width_dispatch(WritebackArgs a) {
  switch (a.width) {
    case 256: stream<LAYERS, 256, DEPTH>(a); break;
    case 512: stream<LAYERS, 512, DEPTH>(a); break;
    case 1024: stream<LAYERS, 1024, DEPTH>(a); break;
    case 2048: stream<LAYERS, 2048, DEPTH>(a); break;
    default: stream<LAYERS, 0, DEPTH>(a); break;
  }
}
template<unsigned DEPTH>
__device__ __forceinline__ void stream_dispatch(WritebackArgs a) {
  switch (a.layers) {
    case 16: stream_width_dispatch<16, DEPTH>(a); break;
    case 32: stream_width_dispatch<32, DEPTH>(a); break;
    case 64: stream_width_dispatch<64, DEPTH>(a); break;
    default: stream_width_dispatch<0, DEPTH>(a); break;
  }
}
}  // namespace hicache_methods

extern "C" __global__ void direct_page_stream4(WritebackArgs a) {
  hicache_methods::stream_dispatch<4>(a);
}
extern "C" __global__ void direct_page_stream8(WritebackArgs a) {
  hicache_methods::stream_dispatch<8>(a);
}
#if !defined(HICACHE_CPU_MODEL)
template<unsigned LAYERS>
__device__ __forceinline__ void shared_width_dispatch(WritebackArgs a, uint4* shared) {
  switch (a.width) {
    case 256: hicache_methods::pipeline<LAYERS, 256>(a, shared); break;
    case 512: hicache_methods::pipeline<LAYERS, 512>(a, shared); break;
    case 1024: hicache_methods::pipeline<LAYERS, 1024>(a, shared); break;
    case 2048: hicache_methods::pipeline<LAYERS, 2048>(a, shared); break;
    default: hicache_methods::pipeline<LAYERS, 0>(a, shared); break;
  }
}
extern "C" __global__ void direct_shared_pipeline(WritebackArgs a) {
  __shared__ __align__(16) uint4 shared[2 * hicache_methods::BUFFER_VECTORS];
  switch (a.layers) {
    case 16: shared_width_dispatch<16>(a, shared); break;
    case 32: shared_width_dispatch<32>(a, shared); break;
    case 64: shared_width_dispatch<64>(a, shared); break;
    default: shared_width_dispatch<0>(a, shared); break;
  }
}
#endif

#endif  // HICACHE_DIRECT_METHODS_CUH
