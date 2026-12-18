// Copyright 2023-2024 SGLang Team. Licensed under Apache-2.0.
// Adapted: fixed device ABI, BF16-only layer-first -> page-first,
// no framework wrappers. Original warp traversal and 64-bit PTX copy preserved.
// Source: sgl-project/sglang, efc9849520216b31b8a4a4322399e47e8dbde067,
// python/sglang/kernels/aot/csrc/kvcacheio/transfer.cu.
#include "writeback_abi.cuh"

__device__ __forceinline__ void copy_row(
    int lane, const uint16_t* from, uint16_t* to, uint32_t width) {
  const uint64_t* src = reinterpret_cast<const uint64_t*>(from);
  uint64_t* dst = reinterpret_cast<uint64_t*>(to);
#pragma unroll
  for (int j = lane; j < static_cast<int>(width / 4); j += 32) {
    uint64_t value;
    asm volatile("ld.global.nc.b64 %0,[%1];" : "=l"(value) : "l"(src + j) : "memory");
    asm volatile("st.global.cg.b64 [%0],%1;" :: "l"(dst + j), "l"(value) : "memory");
  }
}

extern "C" __global__ void writeback(WritebackArgs a) {
  uint32_t tid = blockIdx.x * blockDim.x + threadIdx.x;
  uint32_t warp = tid / 32;
  int lane = tid % 32;
  for (uint32_t i = 0; i < a.items_per_warp; ++i) {
    uint32_t item = warp * a.items_per_warp + i;
    if (item >= a.pages * 64) break;
    int64_t src_token = a.src_indices[item];
    int64_t dst_token = a.dst_indices[item];
    for (uint32_t layer = 0; layer < a.layers; ++layer) {
      const auto* k = reinterpret_cast<const uint16_t*>(a.src_k_layers[layer]);
      const auto* v = reinterpret_cast<const uint16_t*>(a.src_v_layers[layer]);
      uint64_t dst_offset = (dst_token * a.layers + layer) * a.width;
      copy_row(lane, k + src_token * a.width, a.dst_k + dst_offset, a.width);
      copy_row(lane, v + src_token * a.width, a.dst_v + dst_offset, a.width);
    }
  }
}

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

// Author comparison kernel. The complete page-major destination index is
// vectorized across width; source layers remain independent allocations.
extern "C" __global__ void direct_vector(WritebackArgs a) {
  const uint64_t vectors = a.width / 8;
  const uint64_t rows = uint64_t(a.pages) * 64 * a.layers;
  for (uint64_t i = uint64_t(blockIdx.x) * blockDim.x + threadIdx.x;
       i < rows * vectors; i += uint64_t(gridDim.x) * blockDim.x) {
    const uint64_t col = i % vectors;
    const uint64_t row = i / vectors;
    const uint64_t layer = row % a.layers;
    const uint64_t token = row / a.layers;
    const uint64_t src = uint64_t(a.src_indices[token]) * vectors + col;
    const uint64_t dst = (uint64_t(a.dst_indices[token]) * a.layers + layer) * vectors + col;
    const auto* k = reinterpret_cast<const uint4*>(a.src_k_layers[layer]);
    const auto* v = reinterpret_cast<const uint4*>(a.src_v_layers[layer]);
    reinterpret_cast<uint4*>(a.dst_k)[dst] = k[src];
    reinterpret_cast<uint4*>(a.dst_v)[dst] = v[src];
  }
}

// Author optimization candidates; never copied into the agent image.
// A warp owns a row. Specialization removes per-vector 64-bit div/mod and
// reuses each row's mapping/layer pointers across all its 16-byte vectors.
// Four K/V vector pairs are loaded before issuing the corresponding stores.
#include "writeback_abi.cuh"
#if !defined(__CUDA_ARCH__)
#include <cstring>
#endif

namespace hicache_warp {
__device__ __forceinline__ uint4 read_vector(const uint4* pointer) {
#if defined(__CUDA_ARCH__)
  uint4 value;
  asm volatile("ld.global.nc.v4.u32 {%0,%1,%2,%3}, [%4];"
               : "=r"(value.x), "=r"(value.y), "=r"(value.z), "=r"(value.w)
               : "l"(pointer) : "memory");
  return value;
#else
  uint4 value;  // CPU tests exercise the same indexing and dispatch code.
  std::memcpy(&value, pointer, sizeof(value));
  return value;
#endif
}

template<bool THROUGH>
__device__ __forceinline__ void write_vector(uint4* pointer, uint4 value) {
#if defined(__CUDA_ARCH__)
  if constexpr (THROUGH)
    asm volatile("st.global.wt.v4.u32 [%0], {%1,%2,%3,%4};" :: "l"(pointer),
                 "r"(value.x), "r"(value.y), "r"(value.z), "r"(value.w) : "memory");
  else
    asm volatile("st.global.cg.v4.u32 [%0], {%1,%2,%3,%4};" :: "l"(pointer),
                 "r"(value.x), "r"(value.y), "r"(value.z), "r"(value.w) : "memory");
#else
  std::memcpy(pointer, &value, sizeof(value));
#endif
}

template<unsigned L, unsigned WIDTH, bool STAGED, bool THROUGH>
__device__ __forceinline__ void copy(WritebackArgs a) {
  const unsigned layers = L ? L : a.layers;
  const unsigned vectors = (WIDTH ? WIDTH : a.width) / 8;
  const unsigned tokens = (STAGED ? a.chunk_pages : a.pages) * 64;
  const unsigned lane = threadIdx.x & 31;
  const unsigned warp = blockIdx.x * (blockDim.x / 32) + threadIdx.x / 32;
  const unsigned stride = gridDim.x * (blockDim.x / 32);
  // Destination-major rows for host writes; source-major rows for gathering
  // into device scratch. Both preserve request order in the produced layout.
  for (unsigned row = warp; row < tokens * layers; row += stride) {
    const unsigned layer = STAGED ? row / tokens : row % layers;
    const unsigned token = STAGED ? row % tokens : row / layers;
    const unsigned mapping = token + (STAGED ? a.first_page * 64 : 0);
    const unsigned source_offset = unsigned(a.src_indices[mapping]) * vectors;
    const auto* k = reinterpret_cast<const uint4*>(a.src_k_layers[layer]) + source_offset;
    const auto* v = reinterpret_cast<const uint4*>(a.src_v_layers[layer]) + source_offset;
    const unsigned destination_row = STAGED ? token * layers + layer
        : unsigned(a.dst_indices[token]) * layers + layer;
    auto* out_k = reinterpret_cast<uint4*>(STAGED ? a.scratch_k : a.dst_k) + destination_row * vectors;
    auto* out_v = reinterpret_cast<uint4*>(STAGED ? a.scratch_v : a.dst_v) + destination_row * vectors;
#pragma unroll
    for (unsigned group = 0; group < vectors / 32; group += 4) {
      uint4 values_k[4], values_v[4];
#pragma unroll
      for (unsigned i = 0; i < 4; ++i) {
        if (group + i < vectors / 32) {
          const unsigned column = (group + i) * 32 + lane;
          values_k[i] = read_vector(k + column);
          values_v[i] = read_vector(v + column);
        }
      }
#pragma unroll
      for (unsigned i = 0; i < 4; ++i) {
        if (group + i < vectors / 32) {
          const unsigned column = (group + i) * 32 + lane;
          write_vector<THROUGH>(out_k + column, values_k[i]);
          write_vector<THROUGH>(out_v + column, values_v[i]);
        }
      }
    }
  }
}

template<unsigned L, bool STAGED, bool THROUGH>
__device__ __forceinline__ void width_dispatch(WritebackArgs a) {
  switch (a.width) {
    case 256: copy<L, 256, STAGED, THROUGH>(a); break;
    case 512: copy<L, 512, STAGED, THROUGH>(a); break;
    case 1024: copy<L, 1024, STAGED, THROUGH>(a); break;
    case 2048: copy<L, 2048, STAGED, THROUGH>(a); break;
    default: copy<L, 0, STAGED, THROUGH>(a); break;
  }
}

template<bool STAGED, bool THROUGH>
__device__ __forceinline__ void dispatch(WritebackArgs a) {
  switch (a.layers) {
    case 16: width_dispatch<16, STAGED, THROUGH>(a); break;
    case 32: width_dispatch<32, STAGED, THROUGH>(a); break;
    case 64: width_dispatch<64, STAGED, THROUGH>(a); break;
    default: width_dispatch<0, STAGED, THROUGH>(a); break;
  }
}
}  // namespace hicache_warp

extern "C" __global__ void direct_warp_cg(WritebackArgs a) {
  hicache_warp::dispatch<false, false>(a);
}
extern "C" __global__ void direct_warp_wt(WritebackArgs a) {
  hicache_warp::dispatch<false, true>(a);
}
extern "C" __global__ void gather_warp(WritebackArgs a) {
  hicache_warp::dispatch<true, false>(a);
}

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
