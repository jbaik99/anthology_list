// Allocate and first-touch on the already GPU-local CPU affinity before pinning.
#pragma once
#include <cuda.h>
#include <algorithm>
#include <cstddef>
#include <cstring>
#include <stdexcept>
#include <sys/mman.h>

class HostBuffer {
  static constexpr size_t GUARD_BYTES = 4096;
  bool registered_ = false;
  void release() noexcept {
    if (registered_) cuMemHostUnregister(allocation);
    if (allocation) munmap(allocation, size + 2 * GUARD_BYTES);
    allocation = nullptr;
    registered_ = false;
  }
  static void checked(CUresult code) {
    if (code == CUDA_SUCCESS) return;
    const char* name = nullptr;
    cuGetErrorName(code, &name);
    throw std::runtime_error(name ? name : "CUDA host registration failed");
  }
 public:
  unsigned char* allocation = nullptr;
  unsigned char* data = nullptr;
  CUdeviceptr device = 0;
  size_t size;
  explicit HostBuffer(size_t bytes) : size(bytes) {
    void* p = mmap(nullptr, size + 2 * GUARD_BYTES, PROT_READ | PROT_WRITE,
                   MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED) throw std::runtime_error("Host pool mmap failed");
    allocation = static_cast<unsigned char*>(p);
    data = allocation + GUARD_BYTES;
    // A nonzero write faults in every page before the CUDA driver pins it.
    // This is first-touch placement, not a claim that mbind was permitted.
    std::memset(allocation, 0x5a, size + 2 * GUARD_BYTES);
    try {
      checked(cuMemHostRegister(allocation, size + 2 * GUARD_BYTES,
                                CU_MEMHOSTREGISTER_DEVICEMAP));
      registered_ = true;
      CUdeviceptr base = 0;
      checked(cuMemHostGetDevicePointer(&base, allocation, 0));
      device = base + GUARD_BYTES;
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
