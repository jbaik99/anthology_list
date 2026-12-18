// Proposed trusted warm-up only. GPU timestamps provide hardware diagnostics.
#include <cuda_runtime.h>
#include <stddef.h>

extern "C" __global__ void hicache_wake(const uint4* source, uint4* destination,
                                      size_t vectors, unsigned long long* samples) {
  unsigned long long start_cycles = 0, start_ns = 0;
  if (threadIdx.x == 0) {
    start_cycles = clock64();
    asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(start_ns));
  }
  __syncthreads();
  for (size_t i = size_t(blockIdx.x) * blockDim.x + threadIdx.x; i < vectors;
       i += size_t(gridDim.x) * blockDim.x) {
    const uint4 value = source[i];
    asm volatile("st.global.v4.u32 [%0], {%1,%2,%3,%4};" ::
                 "l"(destination + i), "r"(value.x), "r"(value.y),
                 "r"(value.z), "r"(value.w) : "memory");
  }
  __syncthreads();
  if (threadIdx.x == 0) {
    const unsigned long long end_cycles = clock64();
    unsigned long long end_ns;
    asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(end_ns));
    auto* record = samples + size_t(blockIdx.x) * 4;
    record[0] = start_cycles; record[1] = start_ns;
    record[2] = end_cycles; record[3] = end_ns;
  }
}
