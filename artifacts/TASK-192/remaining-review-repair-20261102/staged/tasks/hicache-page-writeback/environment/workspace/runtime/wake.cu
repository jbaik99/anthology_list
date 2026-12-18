// Trusted, fixture-independent SM and mapped-host activity before request release.
// This module shares neither a function nor a launch shape with either submission.
#include <cuda_runtime.h>
#include <stddef.h>

extern "C" __global__ void hicache_wake(const uint4* source, uint4* destination,
                                       size_t vectors) {
  for (size_t i = size_t(blockIdx.x) * blockDim.x + threadIdx.x; i < vectors;
       i += size_t(gridDim.x) * blockDim.x) {
    uint4 value = source[i];
    asm volatile("st.global.v4.u32 [%0], {%1,%2,%3,%4};" ::
                 "l"(destination + i), "r"(value.x), "r"(value.y),
                 "r"(value.z), "r"(value.w) : "memory");
  }
}
