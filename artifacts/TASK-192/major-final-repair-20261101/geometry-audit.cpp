#include <cstddef>
#include <cstdint>
#include <iostream>
struct alignas(16) uint4 { uint32_t x, y, z, w; };
struct Dim { unsigned x = 0; } threadIdx;
#define __device__
#define __forceinline__ inline
#define HICACHE_CPU_MODEL
#include "tma_rows.cuh"
int main() {
  using namespace hicache_host_rows;
  const unsigned geometries[][3]={{16,256,4},{16,1024,4},{32,256,8},{32,1024,16},{64,512,16},{16,2048,64},{64,1024,32},{64,1024,64}};
  std::cout << "[";
  bool first=true;
  for (const auto& g:geometries) {
    WritebackArgs a{};a.layers=g[0];a.width=g[1];a.pages=g[2];
    const bool warp=warp_gather_enabled(a,128,32);
    const auto before=tile_count(a), after=warp ? warp_tile_count(a) : before;
    if (!first) std::cout << ",";
    first=false;
    std::cout << "{\"layers\":" << a.layers << ",\"width\":" << a.width << ",\"pages\":" << a.pages
      << ",\"mapping_modes\":3,\"warp_input\":" << (warp?"true":"false")
      << ",\"old_8KiB_output_instructions\":" << before << ",\"new_output_instructions\":" << after
      << ",\"output_tile_bytes\":" << (warp?WARP_TILE_VECTORS:TILE_VECTORS)*16
      << ",\"rows_per_tile\":" << (warp?warp_rows_per_tile(a):1)
      << ",\"source_and_destination_payload_bytes_each\":" << size_t(a.pages)*64*a.layers*a.width*4 << "}";
  }
  std::cout << "]\n";
}
