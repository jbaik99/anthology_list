#include <cstddef>
#include <cstdint>
#include <iostream>
struct alignas(16) uint4 {uint32_t x,y,z,w;};
struct Dim {unsigned x=1;} threadIdx,blockIdx,blockDim,gridDim;
#define __device__
#define __forceinline__ inline
#include "cooperative_rows.cuh"
int main(){
 unsigned shapes[][3]={{16,256,4},{16,1024,4},{32,256,8},{32,1024,16},{64,512,16},{16,2048,64},{64,1024,32},{64,1024,64}};
 for(auto& s:shapes){WritebackArgs a{};a.layers=s[0];a.width=s[1];a.pages=s[2];
  if(!hicache_cooperative::supported(a,256))return 1;
  auto t=hicache_cooperative::shape(a);
  if(t.rows>1&&t.group!=a.layers)return 2;
  if(64%t.rows||t.rows*t.group*t.vectors>hicache_cooperative::TILE)return 3;
  std::cout<<s[0]<<" "<<s[1]<<" "<<s[2]<<" cooperative tiles="<<hicache_cooperative::tile_count(a)<<"\n";
 }
}
