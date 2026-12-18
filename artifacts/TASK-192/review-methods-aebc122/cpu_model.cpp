// Runs the direct streaming source itself and the shared-pipeline fill/drain
// phases on CPU. This does not simulate CUDA async execution or GPU races.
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
#define HICACHE_CPU_MODEL
#include "direct_methods.cuh"

static void require(bool x, const char* message) {
  if (!x) throw std::runtime_error(message);
}
static uint16_t word(unsigned kv, unsigned layer, size_t offset) {
  constexpr uint16_t edge[]{0,0x8000,0x7f80,0xff80,0x7fc1,1,0xffff};
  return offset % 257 < 7 ? edge[offset % 257]
      : uint16_t(offset * 6271 + layer * 4051 + kv * 8219);
}
static void shared_model(WritebackArgs a) {
  using namespace hicache_methods;
  for (blockIdx.x = 0; blockIdx.x < gridDim.x; ++blockIdx.x) {
    std::array<uint4, 2 * BUFFER_VECTORS> smem{};
    unsigned current = blockIdx.x, slot = 0;
    const unsigned count = tile_count<0>(a);
    if (current >= count) continue;
    for (threadIdx.x = 0; threadIdx.x < blockDim.x; ++threadIdx.x)
      fill(a, decode<0>(a, current), smem.data());
    while (current < count) {
      const unsigned next = current + gridDim.x;
      if (next < count)
        for (threadIdx.x = 0; threadIdx.x < blockDim.x; ++threadIdx.x)
          fill(a, decode<0>(a, next), smem.data() + (slot ^ 1) * BUFFER_VECTORS);
      for (threadIdx.x = 0; threadIdx.x < blockDim.x; ++threadIdx.x)
        drain(a, decode<0>(a, current), smem.data() + slot * BUFFER_VECTORS);
      current = next; slot ^= 1;
    }
  }
}
static void check(unsigned layers, unsigned width, unsigned pages,
                  unsigned mode, unsigned blocks, unsigned threads) {
  constexpr unsigned GUARD = 16;
  const unsigned pool_pages = std::max(5U, pages);
  const unsigned tokens = pool_pages * 64;
  std::vector<std::vector<uint16_t>> sources[2];
  std::vector<uint64_t> pointers[2];
  std::vector<uint16_t> destinations[2], expected[2];
  for (unsigned kv = 0; kv < 2; ++kv) {
    for (unsigned l = 0; l < layers; ++l) {
      sources[kv].emplace_back(size_t(tokens) * width + 2 * GUARD, 0x5aa5);
      auto& s = sources[kv].back();
      for (size_t i = 0; i < size_t(tokens) * width; ++i) s[GUARD+i] = word(kv,l,i);
      pointers[kv].push_back(reinterpret_cast<uint64_t>(s.data() + GUARD));
    }
    destinations[kv].resize(size_t(tokens) * layers * width + 2 * GUARD, 0xa55a);
    expected[kv] = destinations[kv];
  }
  std::mt19937 random(192310 + mode);
  std::vector<unsigned> source_pages(pool_pages), destination_pages(pool_pages);
  std::iota(source_pages.begin(), source_pages.end(), 0);
  std::iota(destination_pages.begin(), destination_pages.end(), 0);
  if (mode == 1) std::reverse(destination_pages.begin(), destination_pages.end());
  if (mode == 2) {
    std::shuffle(source_pages.begin(), source_pages.end(), random);
    std::shuffle(destination_pages.begin(), destination_pages.end(), random);
    if (pages > 1) source_pages[1] = source_pages[0]; // Repeated source is legal.
  }
  std::vector<int64_t> src(pages*64), dst(pages*64);
  for (unsigned p = 0; p < pages; ++p) for (unsigned t = 0; t < 64; ++t) {
    src[p*64+t] = source_pages[p]*64+t;
    dst[p*64+t] = destination_pages[p]*64+t;
    for (unsigned kv = 0; kv < 2; ++kv) for (unsigned l = 0; l < layers; ++l)
      std::copy_n(sources[kv][l].data() + GUARD + src[p*64+t]*width, width,
                  expected[kv].data() + GUARD + (size_t(dst[p*64+t])*layers+l)*width);
  }
  const auto original_src = src, original_dst = dst;
  WritebackArgs a{};
  a.src_k_layers=pointers[0].data(); a.src_v_layers=pointers[1].data();
  a.dst_k=destinations[0].data()+GUARD; a.dst_v=destinations[1].data()+GUARD;
  a.src_indices=src.data(); a.dst_indices=dst.data();
  a.layers=layers; a.width=width; a.pages=pages;
  blockDim.x=threads; gridDim.x=blocks;
  for (unsigned method = 0; method < 3; ++method) {
    for (auto& d:destinations) std::fill(d.begin(),d.end(),0xa55a);
    if (method==2) shared_model(a);
    else for(blockIdx.x=0;blockIdx.x<gridDim.x;++blockIdx.x)
      for(threadIdx.x=0;threadIdx.x<blockDim.x;++threadIdx.x)
        (method==0 ? direct_page_stream4 : direct_page_stream8)(a);
    for(unsigned kv=0;kv<2;++kv) require(destinations[kv]==expected[kv],"output/guard/unselected mismatch");
    require(src==original_src && dst==original_dst,"mapping mutated");
  }
  for (unsigned kv=0;kv<2;++kv) for(unsigned l=0;l<layers;++l) {
    const auto& s=sources[kv][l];
    for(size_t i=0;i<s.size();++i)
      require(s[i]==(i<GUARD || i>=s.size()-GUARD ? uint16_t(0x5aa5) : word(kv,l,i-GUARD)),"source mutated");
  }
}
int main() {
  unsigned cases=0;
  for(auto shape:std::vector<std::array<unsigned,2>>{{16,256},{16,1024},{32,256},{32,1024},{64,512},{16,2048},{64,1024},{7,768},{24,768},{48,1536},{1,8},{3,24}})
    for(unsigned mode=0;mode<3;++mode) {check(shape[0],shape[1],3,mode,3,128);++cases;}
  for(unsigned pages:{0U,1U,31U,32U,33U,64U,65U,127U,128U})
    for(unsigned threads:{32U,256U}) {check(3,24,pages,2,7,threads);++cases;}
  check(1,8,1,2,512,1024); ++cases; // Many CTAs have no assigned tile.
  std::cout<<"Passed "<<cases<<" CPU scenarios, three methods each. CUDA async/synchronization and performance untested.\n";
}
