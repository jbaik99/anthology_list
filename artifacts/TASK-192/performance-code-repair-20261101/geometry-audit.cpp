#include <cstddef>
#include <cstdint>
#include <iostream>
struct alignas(16) uint4 { uint32_t x,y,z,w; };
struct Dim { unsigned x=0; } threadIdx;
#define __device__
#define __forceinline__ inline
#define HICACHE_CPU_MODEL
#include "tma_rows.cuh"
#define hicache_host_rows hicache_previous_16k
#include "before/solution/reference/tma_rows.cuh"
#undef hicache_host_rows
int main() {
  const unsigned geometries[][3]={{16,256,4},{16,1024,4},{32,256,8},{32,1024,16},{64,512,16},{16,2048,64},{64,1024,32},{64,1024,64}};
  std::cout<<"[";
  bool first=true;
  for(const auto& g:geometries){
    WritebackArgs a{};a.layers=g[0];a.width=g[1];a.pages=g[2];
    bool previous_warp=hicache_previous_16k::warp_gather_enabled(a,128,32);
    unsigned previous=previous_warp?hicache_previous_16k::warp_tile_count(a):hicache_previous_16k::tile_count(a);
    unsigned previous_bytes=16*(previous_warp?hicache_previous_16k::WARP_TILE_VECTORS:hicache_previous_16k::TILE_VECTORS);
    if(!first)std::cout<<",";first=false;
    std::cout<<"{\"layers\":"<<a.layers<<",\"width\":"<<a.width<<",\"pages\":"<<a.pages
      <<",\"mapping_modes\":3,\"streaming\":"<<(hicache_host_rows::streaming_enabled(a,256,32)?"true":"false")
      <<",\"original_8KiB_store_count\":"<<hicache_host_rows::tile_count(a)
      <<",\"previous_store_count\":"<<previous<<",\"previous_tile_bytes\":"<<previous_bytes
      <<",\"current_store_count\":"<<hicache_host_rows::stream_tile_count(a)
      <<",\"current_tile_bytes\":"<<hicache_host_rows::STREAM_TILE_VECTORS*16
      <<",\"rows_per_tile\":"<<hicache_host_rows::stream_rows_per_tile(a)
      <<",\"payload_bytes\":"<<size_t(a.pages)*64*a.layers*a.width*4<<"}";
  }
  std::cout<<"]\n";
}
