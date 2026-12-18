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
#include "direct_page_fused.cuh"
#include "subwarp.cuh"
#include "rows_experiment.cuh"
#include "row_copy.cuh"
#include "measured_52e84ae9/tma_rows.cuh"
#include "tma_rows.cuh"
#include "private_rows.cuh"

static void require(bool x, const char* message) {
  if (!x) throw std::runtime_error(message);
}
static uint16_t word(unsigned kv, unsigned layer, size_t offset) {
  constexpr uint16_t edge[]{0,0x8000,0x7f80,0xff80,0x7fc1,1,0xffff};
  return offset % 257 < 7 ? edge[offset % 257]
      : uint16_t(offset * 6271 + layer * 4051 + kv * 8219);
}
template<unsigned LAYERS, unsigned WIDTH>
static void shared_model(WritebackArgs a) {
  using namespace hicache_methods;
  for (blockIdx.x = 0; blockIdx.x < gridDim.x; ++blockIdx.x) {
    std::array<uint4, 2 * BUFFER_VECTORS> smem{};
    unsigned current = blockIdx.x, slot = 0;
    const unsigned count = tile_count<LAYERS, WIDTH>(a);
    if (current >= count) continue;
    for (threadIdx.x = 0; threadIdx.x < blockDim.x; ++threadIdx.x)
      fill<LAYERS, WIDTH>(a, decode<LAYERS, WIDTH>(a, current), smem.data());
    while (current < count) {
      const unsigned next = current + gridDim.x;
      if (next < count)
        for (threadIdx.x = 0; threadIdx.x < blockDim.x; ++threadIdx.x)
          fill<LAYERS, WIDTH>(a, decode<LAYERS, WIDTH>(a, next), smem.data() + (slot ^ 1) * BUFFER_VECTORS);
      for (threadIdx.x = 0; threadIdx.x < blockDim.x; ++threadIdx.x)
        drain<LAYERS, WIDTH>(a, decode<LAYERS, WIDTH>(a, current), smem.data() + slot * BUFFER_VECTORS);
      current = next; slot ^= 1;
    }
  }
}
template<unsigned LAYERS>
static void shared_width_model(WritebackArgs a) {
  switch (a.width) {
    case 256: shared_model<LAYERS, 256>(a); break;
    case 512: shared_model<LAYERS, 512>(a); break;
    case 1024: shared_model<LAYERS, 1024>(a); break;
    case 2048: shared_model<LAYERS, 2048>(a); break;
    default: shared_model<LAYERS, 0>(a); break;
  }
}
static void shared_dispatch_model(WritebackArgs a) {
  switch (a.layers) {
    case 16: shared_width_model<16>(a); break;
    case 32: shared_width_model<32>(a); break;
    case 64: shared_width_model<64>(a); break;
    default: shared_width_model<0>(a); break;
  }
}
// Execute the experiment's actual tile/address/transpose helpers. memcpy models
// bulk engines only: this validates bytes and guards, not Hopper ordering.
// Separate source-read completion from global-write completion. Delayed writes
// own captured bytes, while unread copies still own the original shared slot.
// This is a byte/ownership model, not a simulation of Hopper execution timing.
template<unsigned GROUP>
static std::array<const uint4*, 32> cached_bases_model(WritebackArgs a,
                                                      hicache_host_rows::Tile first) {
  const auto loaded = hicache_host_rows::load_layer_bases<GROUP>(a, first);
  std::array<const uint4*, 32> values{};
  std::copy_n(loaded.value, GROUP, values.begin());
  return values;
}

template<unsigned GROUP, unsigned VECTORS, unsigned ROWS>
static void warp_fill_model(WritebackArgs a, hicache_host_rows::Tile tile, uint4* buffer,
                            const std::array<const uint4*, 32>& bases,
                            std::array<hicache_host_rows::TokenPage, 32>& mappings) {
  hicache_host_rows::LayerBases<GROUP> typed;
  std::copy_n(bases.begin(), GROUP, typed.value);
  for (threadIdx.x = 0; threadIdx.x < 32; ++threadIdx.x)
    hicache_host_rows::warp_prefetch<GROUP, VECTORS, ROWS>(
        a, tile, buffer, typed, mappings[threadIdx.x]);
}

template<unsigned VECTORS, unsigned GROUP = 32>
static void warp_group_dispatch(WritebackArgs a, hicache_host_rows::Tile tile, uint4* buffer,
                                const std::array<const uint4*, 32>& bases,
                                std::array<hicache_host_rows::TokenPage, 32>& mappings) {
  using namespace hicache_host_rows;
  if constexpr (GROUP * VECTORS <= STREAM_TILE_VECTORS) {
    if (tile.layers == GROUP) {
      warp_fill_model<GROUP, VECTORS, STREAM_TILE_VECTORS / (GROUP * VECTORS)>(
          a, tile, buffer, bases, mappings);
      return;
    }
  }
  if constexpr (GROUP > 1) warp_group_dispatch<VECTORS, GROUP / 2>(a, tile, buffer, bases, mappings);
  else throw std::runtime_error("unsupported warp layer group");
}

static void warp_fill_dispatch(WritebackArgs a, hicache_host_rows::Tile tile, uint4* buffer,
                               const std::array<const uint4*, 32>& bases,
                               std::array<hicache_host_rows::TokenPage, 32>& mappings) {
  switch (a.width) {
    case 256: warp_group_dispatch<32>(a,tile,buffer,bases,mappings); break;
    case 512: warp_group_dispatch<64>(a,tile,buffer,bases,mappings); break;
    case 1024: warp_group_dispatch<128>(a,tile,buffer,bases,mappings); break;
    default: throw std::runtime_error("unsupported warp producer width");
  }
}

template<unsigned GROUP = 32>
static void bulk_fill_dispatch(WritebackArgs a, hicache_host_rows::Tile tile, uint4* buffer,
                               const std::array<const uint4*, 32>& bases,
                               hicache_host_rows::TokenPage& mapping) {
  using namespace hicache_host_rows;
  if constexpr (GROUP * 256 <= STREAM_TILE_VECTORS) {
    if (tile.layers == GROUP) {
      LayerBases<GROUP> typed;
      std::copy_n(bases.begin(), GROUP, typed.value);
      stream_prefetch_bulk<GROUP,256,STREAM_TILE_VECTORS/(GROUP*256)>(
          a,tile,buffer,nullptr,typed,mapping);
      return;
    }
  }
  if constexpr (GROUP > 1) bulk_fill_dispatch<GROUP/2>(a,tile,buffer,bases,mapping);
  else throw std::runtime_error("unsupported streaming bulk geometry");
}

static void host_rows_model(WritebackArgs a, bool wait_reads = true, bool wait_writes = true,
                            bool wait_inputs = true, bool sync_inputs = true) {
  using namespace hicache_host_rows;
  struct Pending { unsigned slot; Tile tile; };
  struct Captured { Tile tile; std::vector<uint4> bytes; };
  for (unsigned block = 0; block < gridDim.x; ++block) {
    const bool streaming = streaming_enabled(a, gridDim.x, blockDim.x);
    const bool warp = warp_gather_enabled(a, gridDim.x, blockDim.x);
    if (block >= (streaming ? stream_tile_count(a) : tile_count(a))) continue;
    const Tile first = streaming ? stream_decode(a, block) : decode(a, block);
    const bool cached = streaming || fixed_layer_owner(a, gridDim.x);
    const unsigned group = streaming ? stream_layers_per_tile(a) : layers_per_tile(a.width);
    const unsigned stride = cached ? (gridDim.x / (2 * (a.layers / group))) * first.rows : 0;
    const unsigned count = cached ? (a.pages * 64 - first.token + stride - 1) / stride
        : (tile_count(a) - block + gridDim.x - 1) / gridDim.x;
    TokenPage source_page, destination_page;
    std::array<TokenPage, 32> warp_source_pages{};
    std::array<const uint4*, 32> bases{};
    if (cached) {
      switch (group) {
        case 32: bases = cached_bases_model<32>(a, first); break;
        case 16: bases = cached_bases_model<16>(a, first); break;
        case 8: bases = cached_bases_model<8>(a, first); break;
        case 4: bases = cached_bases_model<4>(a, first); break;
        case 2: bases = cached_bases_model<2>(a, first); break;
        default: bases = cached_bases_model<1>(a, first); break;
      }
    }
    auto tile_at = [&](unsigned step) {
      if (!cached) return decode(a, block + step * gridDim.x);
      Tile tile = first;
      tile.token += step * stride;
      return tile;
    };
    std::array<std::array<uint4, STREAM_TILE_VECTORS>, BUFFER_COUNT> buffer{};
    std::array<std::array<uint4, STREAM_TILE_VECTORS>, BUFFER_COUNT> incoming{};
    std::vector<Pending> pending;
    std::vector<Captured> writes;
    auto prefetch_model = [&](unsigned step, unsigned slot) {
      for (const auto& p : pending) require(p.slot != slot, "live output buffer overwritten");
      const Tile t = tile_at(step);
      require(t.rows * t.layers * t.vectors <= (streaming ? STREAM_TILE_VECTORS : TILE_VECTORS), "host-row tile overflow");
      require((t.token & 63) + t.rows <= 64, "tile crosses a mapping page");
      if (warp) {
        // Delayed input completion lets the model reject missing per-lane
        // waits and publication, rather than making every input synchronous.
        warp_fill_dispatch(a, t, incoming[slot].data(), bases, warp_source_pages);
        return;
      }
      if (streaming) {
        bulk_fill_dispatch(a,t,buffer[slot].data(),bases,source_page);
        return;
      }
      for (unsigned row=0; row<t.rows; ++row) {
        const size_t source_token = cached ? cached_token_index(a.src_indices, t.token+row, source_page)
            : size_t(a.src_indices[t.token+row]);
        require(source_token == size_t(a.src_indices[t.token+row]), "cached source mapping differs");
        const size_t token_offset = source_token * t.vectors;
        for (unsigned layer = 0; layer < t.layers; ++layer)
          std::copy_n(cached ? bases[layer] + token_offset : source_at_offset(a, t, layer, token_offset), t.vectors,
                      buffer[slot].data() + (row*t.layers+layer) * t.vectors);
      }
    };
    auto read_oldest = [&] {
      const auto p = pending.front();
      const auto* begin = buffer[p.slot].data();
      writes.push_back({p.tile, std::vector<uint4>(begin, begin + p.tile.rows * p.tile.layers * p.tile.vectors)});
      pending.erase(pending.begin());
    };
    auto write_oldest = [&] {
      const auto& w = writes.front();
      const size_t token = cached ? cached_token_index(a.dst_indices, w.tile.token, destination_page)
          : size_t(a.dst_indices[w.tile.token]);
      require(token == size_t(a.dst_indices[w.tile.token]), "cached destination mapping differs");
      auto* base = reinterpret_cast<uint4*>(w.tile.kv ? a.dst_v : a.dst_k);
      auto* output = base + (token * a.layers + w.tile.layer) * w.tile.vectors;
      std::copy(w.bytes.begin(), w.bytes.end(), output);
      writes.erase(writes.begin());
    };
    auto publish_inputs = [&](unsigned slot) {
      if (warp && wait_inputs) {
        for (unsigned vector = 0; vector < STREAM_TILE_VECTORS; ++vector)
          if (sync_inputs || vector % 32 == 0)
            buffer[slot][vector] = incoming[slot][vector];
      }
    };
    if (streaming) {
      for (unsigned step=0; step<count; ++step) {
        prefetch_model(step,0);
        publish_inputs(0);
        pending.push_back({0,tile_at(step)});
        // Single-buffer reuse requires this output's source-read completion.
        // Captured host writes may remain pending across subsequent refills.
        if (wait_reads) while (!pending.empty()) read_oldest();
        while (writes.size()>8) write_oldest();
      }
    } else {
      for (unsigned slot = 0; slot < 2; ++slot) {
        if (slot < count) prefetch_model(slot, slot);
      }
      unsigned slot = 0;
      for (unsigned step = 0; step < count; ++step) {
        publish_inputs(slot);
        pending.push_back({slot, tile_at(step)});
        if (wait_reads) while (pending.size() > 1) read_oldest();
        // Eight is an adversarial CPU-model schedule, not a device queue limit.
        while (writes.size() > 8) write_oldest();
        const unsigned next = step + 2;
        if (next < count) prefetch_model(next, prefetch_slot(slot));
        slot = next_slot(slot);
      }
    }
    if (wait_writes) {
      while (!pending.empty()) read_oldest();
      while (!writes.empty()) write_oldest();
    }
  }
}

static void tma_model(WritebackArgs a) {
  using namespace hicache_tma;
  for (blockIdx.x = 0; blockIdx.x < gridDim.x; ++blockIdx.x) {
    std::array<uint4, TILE_VECTORS> input{}, output{};
    for (unsigned index = blockIdx.x; index < tile_count(a); index += gridDim.x) {
      Tile t = decode(a, index);
      require(t.layers * t.tokens * t.vectors <= TILE_VECTORS, "TMA tile overflow");
      for (unsigned l = 0; l < t.layers; ++l)
        std::copy_n(source(a, t, l), t.tokens * t.vectors,
                    input.data() + l * t.tokens * t.vectors);
      for (threadIdx.x = 0; threadIdx.x < blockDim.x; ++threadIdx.x)
        transpose(t, input.data(), output.data());
      for (unsigned token = 0; token < t.tokens; ++token)
        std::copy_n(output.data() + token * t.layers * t.vectors,
                    t.layers * t.vectors, destination(a, t, token));
    }
  }
}
// Execute the submitted cooperative fill/drain helpers. Deferred fills model
// input completion; the independent scalar indexed-copy below is the oracle.
template<unsigned GROUP, unsigned VECTORS, unsigned ROWS>
static void cooperative_typed(WritebackArgs a, bool safe_reuse, bool finish_stores,
                              bool wait_inputs, bool publish_inputs,
                              bool independent_threads = false) {
  namespace co = hicache_cooperative;
  constexpr bool bulk = VECTORS * 16 > 2048;
  for (blockIdx.x = 0; blockIdx.x < gridDim.x; ++blockIdx.x) {
    if (blockIdx.x >= co::tile_count(a)) continue;
    co::Storage storage{};
    auto tile = co::decode(a, blockIdx.x);
    const unsigned stride = gridDim.x / (2 * (a.layers / GROUP)) * ROWS;
    std::array<co::Bases<GROUP,bulk>,128> pointers{};
    std::array<co::Page,128> source_page{}, destination_page{};
    for (threadIdx.x=0; threadIdx.x<128; ++threadIdx.x)
      pointers[threadIdx.x]=co::bases<GROUP,bulk>(a,tile);
    if constexpr (!bulk) {
      if (independent_threads) {
        // Let each randomly ordered thread finish every tile before another
        // thread progresses. Cross-thread dependencies in fill/drain cannot
        // hide behind a lockstep CPU simulation under this valid schedule.
        std::array<unsigned,128> order{};
        std::iota(order.begin(),order.end(),0);
        std::mt19937 schedule(1921102 + blockIdx.x);
        std::shuffle(order.begin(),order.end(),schedule);
        const auto first=tile;
        for (unsigned thread:order) {
          threadIdx.x=thread;
          auto current=first;
          unsigned slot=0;
          for (;current.token<a.pages*64;current.token+=stride,slot^=1) {
            if (wait_inputs && (publish_inputs || thread<32))
              co::fill<GROUP,VECTORS,ROWS,bulk>(a,current,storage.bytes[slot],nullptr,
                                              pointers[thread],source_page[thread]);
            auto next=current;next.token+=stride;
            if (!safe_reuse && next.token<a.pages*64)
              co::fill<GROUP,VECTORS,ROWS,bulk>(a,next,storage.bytes[slot],nullptr,
                                              pointers[thread],source_page[thread]);
            if (finish_stores || next.token<a.pages*64)
              co::drain<GROUP,VECTORS,ROWS>(a,current,storage.bytes[slot],destination_page[thread]);
          }
        }
        continue;
      }
    }
    unsigned slot=0;
    for (; tile.token<a.pages*64; tile.token+=stride,slot^=1) {
      if (wait_inputs) {
        for (threadIdx.x=0; threadIdx.x<(publish_inputs?128:32); ++threadIdx.x)
          co::fill<GROUP,VECTORS,ROWS,bulk>(a,tile,storage.bytes[slot],nullptr,
                                          pointers[threadIdx.x],source_page[threadIdx.x]);
      }
      auto next=tile; next.token+=stride;
      // Deliberately wrong reuse is a negative control, not an alternate path.
      if (!safe_reuse && next.token<a.pages*64)
        for (threadIdx.x=0; threadIdx.x<128; ++threadIdx.x)
          co::fill<GROUP,VECTORS,ROWS,bulk>(a,next,storage.bytes[slot],nullptr,
                                          pointers[threadIdx.x],source_page[threadIdx.x]);
      if (finish_stores || next.token<a.pages*64)
        for (threadIdx.x=0; threadIdx.x<128; ++threadIdx.x)
          co::drain<GROUP,VECTORS,ROWS>(a,tile,storage.bytes[slot],destination_page[threadIdx.x]);
    }
  }
}
template<unsigned VECTORS, unsigned GROUP=32>
static void cooperative_group(WritebackArgs a, bool r, bool s, bool w, bool p) {
  namespace co=hicache_cooperative;
  if constexpr (GROUP*VECTORS<=co::TILE) {
    if (co::shape(a).group==GROUP) {
      constexpr unsigned capacity=co::TILE/(GROUP*VECTORS);
      constexpr unsigned rows=capacity<64?capacity:64;
      if (co::shape(a).rows==rows) cooperative_typed<GROUP,VECTORS,rows>(a,r,s,w,p);
      else cooperative_typed<GROUP,VECTORS,1>(a,r,s,w,p);
      return;
    }
  }
  if constexpr (GROUP>1) cooperative_group<VECTORS,GROUP/2>(a,r,s,w,p);
  else throw std::runtime_error("unsupported cooperative group");
}
static void cooperative_model(WritebackArgs a, bool r, bool s, bool w, bool p,
                              bool independent_threads = false) {
  if (blockDim.x!=128 || !hicache_cooperative::supported(a,gridDim.x)) {
    for(blockIdx.x=0;blockIdx.x<gridDim.x;++blockIdx.x)
      for(threadIdx.x=0;threadIdx.x<blockDim.x;++threadIdx.x) hicache_cooperative::fallback(a);
    return;
  }
  if(a.width==256) {
    if(a.layers==16) cooperative_typed<16,32,2>(a,r,s,w,p,independent_threads);
    else cooperative_typed<32,32,1>(a,r,s,w,p,independent_threads);
  } else if(a.width==512) cooperative_typed<16,64,1>(a,r,s,w,p,independent_threads);
  else if(a.width==1024) cooperative_typed<8,128,1>(a,r,s,w,p,independent_threads);
  else cooperative_typed<4,256,1>(a,r,s,w,p,independent_threads);
}

static void check(unsigned layers, unsigned width, unsigned pages,
                  unsigned mode, unsigned blocks, unsigned threads,
                  unsigned first_method = 0, unsigned last_method = 13,
                  bool wait_reads = true, bool wait_writes = true,
                  bool wait_inputs = true, bool sync_inputs = true) {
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
  for (unsigned method = first_method; method < last_method; ++method) {
    for (auto& d:destinations) std::fill(d.begin(),d.end(),0xa55a);
    if (method==15) {
      if (width==2048) cooperative_model(a,wait_reads,wait_writes,wait_inputs,sync_inputs,true);
      else for(blockIdx.x=0;blockIdx.x<gridDim.x;++blockIdx.x)
        for(threadIdx.x=0;threadIdx.x<blockDim.x;++threadIdx.x) direct_private_rows(a);
    }
    else if (method==14) cooperative_model(a,wait_reads,wait_writes,wait_inputs,sync_inputs,true);
    else if (method==13) cooperative_model(a,wait_reads,wait_writes,wait_inputs,sync_inputs);
    else if (method==12) host_rows_model(a, wait_reads, wait_writes, wait_inputs, sync_inputs);
    else if (method==11) tma_model(a);
    else if (method==3) shared_model<0, 0>(a);
    else if (method==2) shared_dispatch_model(a);
    else for(blockIdx.x=0;blockIdx.x<gridDim.x;++blockIdx.x)
      for(threadIdx.x=0;threadIdx.x<blockDim.x;++threadIdx.x)
        (method==0 ? direct_page_stream4 : method==1 ? direct_page_stream8 :
         method==4 ? direct_page_fused : method==5 ? direct_subwarp8 :
         method==6 ? direct_subwarp16 : method==7 ? direct_striped8 :
         method==8 ? direct_striped16 : method==9 ? direct_rows8 : direct_layer_rows16)(a);
    for(unsigned kv=0;kv<2;++kv) require(destinations[kv]==expected[kv],"output/guard/unselected mismatch");
    require(src==original_src && dst==original_dst,"mapping mutated");
  }
  for (unsigned kv=0;kv<2;++kv) for(unsigned l=0;l<layers;++l) {
    const auto& s=sources[kv][l];
    for(size_t i=0;i<s.size();++i)
      require(s[i]==(i<GUARD || i>=s.size()-GUARD ? uint16_t(0x5aa5) : word(kv,l,i-GUARD)),"source mutated");
  }
}
int main(int argc, char** argv) {
  unsigned cases=0;
  if (argc>1 && std::string(argv[1])=="--private") {
    for (auto shape:std::vector<std::array<unsigned,3>>{
        {16,256,4},{16,1024,4},{32,256,8},{32,1024,16},
        {64,512,16},{16,2048,64},{64,1024,32},{64,1024,64}})
      for(unsigned mode=0;mode<3;++mode) {
        check(shape[0],shape[1],shape[2],mode,256,128,15,16);++cases;
      }
    for(auto shape:std::vector<std::array<unsigned,2>>{{1,8},{7,256},{7,768},{16,4096}})
      for(unsigned pages:{0U,1U,3U,65U,128U}) {
        check(shape[0],shape[1],pages,2,256,128,15,16);++cases;
      }
    for(unsigned mode=0;mode<3;++mode) {
      check(16,256,128,mode,256,128,15,16);++cases;
    }
    // An invalid block partition or a different thread count must use the
    // general exact-copy path rather than lose part of the source mapping.
    check(16,1024,3,2,7,128,15,16);++cases;
    check(16,1024,3,2,256,64,15,16);++cases;
    std::cout<<"Passed "<<cases<<" private-row CPU scenarios, including all 24 full payloads.\n";
    return 0;
  }
  if (argc>1 && std::string(argv[1])=="--cooperative") {
    for (auto shape:std::vector<std::array<unsigned,3>>{
        {16,256,4},{16,1024,4},{32,256,8},{32,1024,16},
        {64,512,16},{16,2048,64},{64,1024,32},{64,1024,64}})
      for(unsigned mode=0;mode<3;++mode) {
        check(shape[0],shape[1],shape[2],mode,256,128,14,15);++cases;
      }
    for(auto shape:std::vector<std::array<unsigned,2>>{{1,8},{7,256},{7,768},{16,4096}})
      for(unsigned pages:{0U,1U,3U,65U,128U}) {
        check(shape[0],shape[1],pages,2,256,128,14,15);++cases;
      }
    for(unsigned mode=0;mode<3;++mode) {
      check(16,256,128,mode,256,128,14,15);++cases;
    }
    for(unsigned missing=0;missing<4;++missing) {
      bool rejected=false;
      try {check(16,256,4,2,2,128,14,15,missing!=0,missing!=1,missing!=2,missing!=3);}
      catch(const std::runtime_error&) {rejected=true;}
      require(rejected,"cooperative missing completion/reuse/producer escaped");
    }
    std::cout<<"Passed "<<cases<<" cooperative CPU scenarios, including all 24 full payloads; rejected four negative controls. Independent per-thread schedules checked.\n";
    return 0;
  }
  if (argc > 1 && std::string(argv[1]) == "--warp-input") {
    using namespace hicache_host_rows;
    for (unsigned pages : {1U,8U,9U,16U,32U,64U,128U}) {
      WritebackArgs policy{}; policy.layers=16; policy.pages=pages;
      for (unsigned width : {256U,512U,1024U}) {
        policy.width=width;
        require(warp_gather_enabled(policy,256,32),"small operands must use warp input at every request size");
      }
      for (unsigned width : {2048U,4096U}) {
        policy.width=width;
        require(!warp_gather_enabled(policy,256,32),"wide operands must retain bulk input");
      }
    }
    for (auto shape : std::vector<std::array<unsigned,3>>{
        {16,256,4},{16,1024,4},{32,256,8}})
      for (unsigned mode=0; mode<3; ++mode) {
        check(shape[0],shape[1],shape[2],mode,256,32,12,13); ++cases;
      }
    // Coalescing may join tokens only inside the same mapped page and only
    // when the full layer dimension is present. Exercise 1..64 rows per tile,
    // empty CTAs, scattered page transitions, and repeated source pages.
    for (unsigned layers : {1U,2U,4U,8U,16U,32U,64U})
      for (unsigned width : {256U,512U,1024U})
        for (unsigned pages : {1U,3U}) for (unsigned mode=0; mode<3; ++mode) {
          check(layers,width,pages,mode,256,32,12,13); ++cases;
        }
    for (unsigned layers : {16U,64U}) for (unsigned width : {512U,2048U})
      for (unsigned pages : {1U,3U,8U}) for (unsigned mode=0; mode<3; ++mode) {
        check(layers,width,pages,mode,64,32,12,13); ++cases;
      }
    for (unsigned missing=0; missing<4; ++missing) {
      bool rejected=false;
      try {
        check(16,256,4,2,64,32,12,13,missing!=0,missing!=1,missing!=2,missing!=3);
      } catch (const std::runtime_error&) { rejected=true; }
      require(rejected, "missing warp/input/output synchronization escaped the model");
    }
    std::cout << "Passed " << cases << " warp-input byte scenarios and four negative controls.\n";
    return 0;
  }
  if (argc > 1) {
    // Full-sized data for all 15 large regression cases, one case at a time.
    // Only the newly submitted kernel runs; no CUDA timing is inferred.
    for (auto shape:std::vector<std::array<unsigned,3>>{
        {32,1024,16},{64,512,16},{16,2048,64},{64,1024,32},{64,1024,64}})
      for (unsigned mode=0;mode<3;++mode) {
        check(shape[0],shape[1],shape[2],mode,argc > 2 ? 256 : 128,argc > 2 ? 32 : 256,argc > 2 ? 12 : 4,argc > 2 ? 13 : 5); ++cases;
      }
    std::cout<<"Passed "<<cases<<" full-sized large CPU scenarios. GPU behavior untested.\n";
    return 0;
  }
  for(auto shape:std::vector<std::array<unsigned,2>>{
      {16,256},{16,512},{16,1024},{16,2048},
      {32,256},{32,512},{32,1024},{32,2048},
      {64,256},{64,512},{64,1024},{64,2048},
      {7,768},{24,768},{48,1536},{16,768},{7,256},{1,8},{3,24}})
    for(unsigned mode=0;mode<3;++mode) {check(shape[0],shape[1],3,mode,3,128);++cases;}
  for(unsigned pages:{0U,1U,31U,32U,33U,64U,65U,127U,128U})
    for(unsigned threads:{32U,256U}) {check(3,24,pages,2,7,threads);++cases;}
  check(1,8,1,2,512,1024); ++cases; // Many CTAs have no assigned tile.
  // Page/KV ownership must partition slices for grids that are not multiples
  // of twice the page count, including the selected 32 and 128 CTA launches.
  for(unsigned pages:{0U,1U,3U,5U,16U,17U})
    for(unsigned blocks:{1U,2U,5U,7U,31U,32U,33U,128U}) {
      check(3,24,pages,2,blocks,128); ++cases;
    }
  // Exercise actual multi-slice pages with both common and generic dimensions.
  for(auto shape:std::vector<std::array<unsigned,2>>{{16,256},{7,768}})
    for(unsigned blocks:{32U,128U}) {check(shape[0],shape[1],5,2,blocks,128);++cases;}
  // The submitted global launch, on every primary geometry and mapping mode.
  // The original eight-page proposal workload exercises the new TMA plan too.
  for (unsigned mode = 0; mode < 3; ++mode)
    check(32, 256, 8, mode, 16, 128, 11, 12);
  std::cout << "Passed 3 original eight-page TMA scenarios.\n";
  for (unsigned layers : {16U,64U}) for (unsigned width : {256U,1024U})
    for (unsigned pages : {1U,4U}) for (unsigned mode=0;mode<3;++mode) {
      check(layers,width,pages,mode,128,256); ++cases;
    }
  for (auto shape : std::vector<std::array<unsigned, 3>>{{16,256,4},{16,1024,4},{32,256,8}})
    for (unsigned mode=0; mode<3; ++mode) check(shape[0],shape[1],shape[2],mode,64,32,12,13);
  for (bool skip_reads : {true, false}) {
    bool rejected = false;
    try {
      check(3,24,1,2,1,32,12,13,!skip_reads,skip_reads);
    } catch (const std::runtime_error& error) {
      const std::string reason = error.what();
      rejected = reason == (skip_reads ? "live output buffer overwritten" :
                                         "output/guard/unselected mismatch");
    }
    require(rejected, "missing bulk read/write wait escaped the ownership model");
  }
  std::cout << "Rejected missing source-read and final-write waits.\n";
  std::cout<<"Passed "<<cases<<" CPU scenarios, thirteen execution paths each. CUDA async/synchronization and performance untested.\n";
}
