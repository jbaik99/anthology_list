// One CUDA-owned, cacheable pinned allocation path for every mapped host pool.
#pragma once
#include <cuda.h>
#include <algorithm>
#include <cstddef>
#include <cstring>
#include <stdexcept>

class HostBuffer {
  static constexpr size_t GUARD_BYTES = 4096;
  void release() noexcept {
    if (allocation) cuMemFreeHost(allocation);
    allocation = nullptr;
  }
  static void checked(CUresult code) {
    if (code == CUDA_SUCCESS) return;
    const char* name = nullptr;
    cuGetErrorName(code, &name);
    throw std::runtime_error(name ? name : "CUDA pinned host allocation failed");
  }
 public:
  unsigned char* allocation = nullptr;
  unsigned char* data = nullptr;
  CUdeviceptr device = 0;
  unsigned allocation_flags = 0;
  size_t size;
  explicit HostBuffer(size_t bytes) : size(bytes) {
    void* p = nullptr;
    checked(cuMemHostAlloc(&p, size + 2 * GUARD_BYTES, CU_MEMHOSTALLOC_DEVICEMAP));
    allocation = static_cast<unsigned char*>(p);
    data = allocation + GUARD_BYTES;
    try {
      checked(cuMemHostGetFlags(&allocation_flags, allocation));
      if (allocation_flags != CU_MEMHOSTALLOC_DEVICEMAP)
        throw std::runtime_error("Unexpected CUDA pinned host allocation flags");
      CUdeviceptr base = 0;
      checked(cuMemHostGetDevicePointer(&base, allocation, 0));
      device = base + GUARD_BYTES;
      // Keep ordinary CPU caching: every call resets and reads the whole pool.
      // WC allocations make those required CPU reads prohibitively expensive.
      std::memset(allocation, 0x5a, size + 2 * GUARD_BYTES);
    } catch (...) { release(); throw; }
  }
  HostBuffer(const HostBuffer&) = delete;
  HostBuffer& operator=(const HostBuffer&) = delete;
  void reset_guards() {
    std::memset(allocation, 0x5a, GUARD_BYTES);
    std::memset(data + size, 0x5a, GUARD_BYTES);
  }
  bool guards() const {
    for (auto ptr : {allocation, data + size})
      if (!std::all_of(ptr, ptr + GUARD_BYTES, [](auto b) { return b == 0x5a; })) return false;
    return true;
  }
  ~HostBuffer() { release(); }
};
