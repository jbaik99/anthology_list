// Execute the actual independent-thread device indexing on CPU. PTX/cache
// semantics and GPU performance still require the hosted CUDA checks.
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <numeric>
#include <random>
#include <stdexcept>
#include <vector>

struct alignas(16) uint4 { uint32_t x, y, z, w; };
struct Dim { unsigned x = 1; } threadIdx, blockIdx, blockDim, gridDim;
#define __device__
#define __global__
#define __forceinline__ inline
#include "../comparator/warp_vector.cuh"
#include "../comparator/gather_page.cuh"
#include "../comparator/subwarp.cuh"
#include "../comparator/rows_experiment.cuh"
#include "../comparator/gather_tiles.cuh"
#include "../../environment/workspace/runtime/copy_runs.h"

namespace {
constexpr unsigned GUARD = 16, TOKENS = 5 * 64;
uint16_t source_word(unsigned kv, unsigned layer, size_t offset) {
  const std::array<uint16_t, 7> edges{0x0000, 0x8000, 0x7f80, 0xff80, 0x7fc1, 0x0001, 0xffff};
  return offset % 257 < edges.size() ? edges[offset % 257]
      : uint16_t(offset * 6271U + layer * 4051U + kv * 8219U);
}
void require(bool value, const char* message) {
  if (!value) throw std::runtime_error(message);
}
void check_copy_runs() {
  std::mt19937 random(192);
  for (unsigned count : {0U, 1U, 3U, 64U, 128U}) {
    std::vector<unsigned> pages(128);
    std::iota(pages.begin(), pages.end(), 0);
    for (unsigned mode = 0; mode < 3; ++mode) {
      if (mode == 1) std::reverse(pages.begin(), pages.end());
      if (mode == 2) std::shuffle(pages.begin(), pages.end(), random);
      for (unsigned chunk : {1U, 2U, 8U, 128U}) {
        std::vector<unsigned> actual(128 * 13, 0xdead), expected = actual;
        for (unsigned first = 0; first < count; first += chunk) {
          const unsigned n = std::min(chunk, count - first);
          std::vector<unsigned> scratch(n * 13);
          for (unsigned i = 0; i < scratch.size(); ++i) scratch[i] = first * 13 + i + 1;
          for (unsigned p = 0; p < n; ++p)
            std::copy_n(scratch.begin() + p * 13, 13, expected.begin() + pages[first + p] * 13);
          copy_runs(pages, first, n, [&](unsigned offset, unsigned destination, unsigned length) {
            require(offset + length <= n && destination + length <= 128, "Invalid copy run bounds");
            std::copy_n(scratch.begin() + offset * 13, length * 13, actual.begin() + destination * 13);
          });
        }
        require(actual == expected, "Copy descriptors changed selected/unselected data");
      }
    }
  }
}
void check_order_statistics() {
  std::mt19937 random(192862);
  for (unsigned count = 1; count <= 128; ++count) {
    std::vector<unsigned> pages(128);
    std::iota(pages.begin(), pages.end(), 0);
    for (unsigned repeat = 0; repeat < 8; ++repeat) {
      std::shuffle(pages.begin(), pages.end(), random);
      std::array<unsigned, 4> bits{};
      std::vector<unsigned> selected(pages.begin(), pages.begin() + count);
      for (unsigned page : selected) bits[page / 32] |= 1u << (page & 31);
      std::sort(selected.begin(), selected.end());
      for (unsigned i = 0; i < count; ++i)
        require(hicache_tiles::destination_at_rank(bits[0], bits[1], bits[2], bits[3], i) == selected[i],
                "128-page order statistic mismatch");
    }
  }
}
void run(unsigned layers, unsigned width, unsigned pages, unsigned first, unsigned chunk,
         bool duplicate = false, unsigned blocks = 3, unsigned threads = 128, bool page_only = false) {
  std::vector<std::vector<uint16_t>> sources[2];
  std::vector<uint64_t> pointers[2];
  std::vector<uint16_t> destinations[2], expected[2], scratch[2], expected_scratch[2];
  const size_t pool_words = size_t(TOKENS) * layers * width;
  const size_t scratch_words = size_t(chunk) * 64 * layers * width;
  for (unsigned kv = 0; kv < 2; ++kv) {
    for (unsigned layer = 0; layer < layers; ++layer) {
      sources[kv].emplace_back(size_t(TOKENS) * width + 2 * GUARD, 0x5aa5);
      auto& s = sources[kv].back();
      for (size_t i = 0; i < size_t(TOKENS) * width; ++i) s[GUARD + i] = source_word(kv, layer, i);
      pointers[kv].push_back(reinterpret_cast<uint64_t>(s.data() + GUARD));
    }
    destinations[kv].assign(pool_words + 2 * GUARD, 0x6bb6);
    expected[kv] = destinations[kv];
    scratch[kv].assign(scratch_words + 2 * GUARD, 0x7cc7);
    expected_scratch[kv] = scratch[kv];
  }
  std::array<int64_t, 3 * 64> src{}, dst{};
  const unsigned sp[3]{4, duplicate ? 4U : 0U, 2}, dp[3]{1, 4, 0};
  for (unsigned p = 0; p < pages; ++p) for (unsigned t = 0; t < 64; ++t) {
    src[p * 64 + t] = sp[p] * 64 + t;
    dst[p * 64 + t] = dp[p] * 64 + t;
    for (unsigned kv = 0; kv < 2; ++kv) for (unsigned l = 0; l < layers; ++l) {
      const auto* source = sources[kv][l].data() + GUARD + src[p * 64 + t] * width;
      const size_t offset = (size_t(dst[p * 64 + t]) * layers + l) * width;
      std::copy(source, source + width, expected[kv].begin() + GUARD + offset);
      if (p >= first && p < first + chunk) {
        const size_t dense = (size_t((p - first) * 64 + t) * layers + l) * width;
        std::copy(source, source + width, expected_scratch[kv].begin() + GUARD + dense);
      }
    }
  }
  const auto original_src = src, original_dst = dst;
  const auto original_k = pointers[0], original_v = pointers[1];
  WritebackArgs a{};
  a.src_k_layers = pointers[0].data(); a.src_v_layers = pointers[1].data();
  a.dst_k = destinations[0].data() + GUARD; a.dst_v = destinations[1].data() + GUARD;
  a.scratch_k = scratch[0].data() + GUARD; a.scratch_v = scratch[1].data() + GUARD;
  a.src_indices = src.data(); a.dst_indices = dst.data();
  a.layers = layers; a.width = width; a.pages = pages; a.first_page = first; a.chunk_pages = chunk;
  using Kernel = void(*)(WritebackArgs);
  for (Kernel kernel : {direct_warp_cg, direct_warp_wt, gather_warp, gather_page_reuse, gather_tiles, gather_sorted_tiles,
                        direct_subwarp8, direct_subwarp16, direct_striped8, direct_striped16,
                        direct_rows8}) {
    if (page_only && kernel != gather_page_reuse) continue;
    for (unsigned kv = 0; kv < 2; ++kv) {
      std::fill(destinations[kv].begin(), destinations[kv].end(), 0x6bb6);
      std::fill(scratch[kv].begin(), scratch[kv].end(), 0x7cc7);
    }
    gridDim.x = blocks; blockDim.x = threads;
    for (blockIdx.x = 0; blockIdx.x < gridDim.x; ++blockIdx.x)
      for (threadIdx.x = 0; threadIdx.x < blockDim.x; ++threadIdx.x) kernel(a);
    for (unsigned kv = 0; kv < 2; ++kv) {
      if (kernel == gather_warp || kernel == gather_page_reuse || kernel == gather_tiles || kernel == gather_sorted_tiles) {
        auto sorted_expected = expected_scratch[kv];
        if (kernel == gather_sorted_tiles) {
          std::vector<unsigned> order(pages);
          std::iota(order.begin(), order.end(), 0);
          std::sort(order.begin(), order.end(), [&](unsigned x, unsigned y) { return dp[x] < dp[y]; });
          for (unsigned p = 0; p < chunk; ++p) {
            const unsigned request = order[first + p];
            for (unsigned t = 0; t < 64; ++t) for (unsigned l = 0; l < layers; ++l) {
              const auto* from = sources[kv][l].data() + GUARD + (sp[request] * 64 + t) * width;
              std::copy_n(from, width, sorted_expected.begin() + GUARD +
                          ((size_t(p) * 64 + t) * layers + l) * width);
            }
          }
        }
        require(scratch[kv] == sorted_expected, "Gather output/guard mismatch");
        require(std::all_of(destinations[kv].begin(), destinations[kv].end(),
                           [](auto word) { return word == 0x6bb6; }), "Gather touched host destination");
      } else {
        require(destinations[kv] == expected[kv], "Direct output/unselected/guard mismatch");
        require(std::all_of(scratch[kv].begin(), scratch[kv].end(),
                           [](auto word) { return word == 0x7cc7; }), "Direct touched scratch");
      }
      for (unsigned l = 0; l < layers; ++l) {
        const auto& s = sources[kv][l];
        for (size_t i = 0; i < s.size(); ++i) {
          const auto value = i < GUARD || i >= s.size() - GUARD ? uint16_t(0x5aa5)
              : source_word(kv, l, i - GUARD);
          require(s[i] == value, "Source/guard changed");
        }
      }
    }
    require(src == original_src && dst == original_dst, "Mappings changed");
    require(pointers[0] == original_k && pointers[1] == original_v, "Layer pointers changed");
  }
}
}  // namespace

int main() {
  check_copy_runs();
  check_order_statistics();
  unsigned shapes = 0;
  for (unsigned l : {16U, 32U, 64U}) for (unsigned d : {256U, 512U, 1024U, 2048U}) {
    run(l, d, 3, 1, 2);  // Unordered pages, nonzero chunk offset and partial chunk.
    ++shapes;
  }
  run(7, 768, 3, 2, 1);  // Generic shape fallback.
  run(16, 256, 1, 0, 1);
  run(16, 256, 0, 0, 0);
  for (unsigned threads : {32U, 128U, 256U}) {
    run(7, 768, 3, 0, 3, true, 2, threads, true);
    run(1, 24, 3, 1, 2, true, 128, threads, true);  // Tail vectors, idle CTAs.
  }
  std::cout << "CPU indexing passed: " << shapes << " specialized shapes, fallback, single and empty; 10 kernels each; page-gather duplicates and tails\n";
}
