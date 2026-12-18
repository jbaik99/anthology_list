#pragma once
#include <stdint.h>

// Fixed v1 device ABI. All pointers refer only to runtime-owned working buffers.
// BF16 values are opaque uint16_t storage; no numerical conversions are allowed.
struct WritebackArgs {
  const uint64_t* src_k_layers;
  const uint64_t* src_v_layers;
  uint16_t* dst_k;
  uint16_t* dst_v;
  const int64_t* src_indices;  // Full current mapping, expanded to token indices.
  const int64_t* dst_indices;
  uint16_t* scratch_k;        // Current slot only; null for direct execution.
  uint16_t* scratch_v;
  uint32_t layers;
  uint32_t width;
  uint32_t pages;
  uint32_t first_page;        // First mapping entry in the current chunk.
  uint32_t chunk_pages;
  uint32_t items_per_warp;    // ceil(pages * 64 / (blocks * threads / 32)).
};

// Entry points have exactly this signature (names are selected by plan.json):
// extern "C" __global__ void writeback(WritebackArgs args);
// Staged scratch is [chunk_pages * 64, layers, width], separately for K and V.
