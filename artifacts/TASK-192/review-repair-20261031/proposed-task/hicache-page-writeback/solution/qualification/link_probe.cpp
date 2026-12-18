// Trusted author diagnostic only. Never used as the task's scoring baseline.
// Build/run only after separate authorization, on the hosted CUDA image.
#include <cuda.h>
#include <algorithm>
#include <chrono>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <vector>

void checked(CUresult status) {
  if (status == CUDA_SUCCESS) return;
  const char* name = nullptr;
  cuGetErrorName(status, &name);
  throw std::runtime_error(name ? name : "CUDA failure");
}

int main() {
  try {
    checked(cuInit(0));
    int count;
    checked(cuDeviceGetCount(&count));
    if (count != 1) throw std::runtime_error("Exactly one visible GPU required");
    CUdevice device;
    checked(cuDeviceGet(&device, 0));
    int pageable, host_tables;
    checked(cuDeviceGetAttribute(&pageable, CU_DEVICE_ATTRIBUTE_PAGEABLE_MEMORY_ACCESS, device));
    checked(cuDeviceGetAttribute(&host_tables, CU_DEVICE_ATTRIBUTE_PAGEABLE_MEMORY_ACCESS_USES_HOST_PAGE_TABLES, device));
    std::cout << "pageable_access=" << pageable << " host_page_tables=" << host_tables << "\n";
    // This trusted transfer-only diagnostic can report on an HMM host; it does
    // not execute candidate code or override the evaluator's admission gate.
    CUcontext context;
    checked(cuCtxCreate(&context, CU_CTX_SCHED_BLOCKING_SYNC, device));
    CUstream stream;
    checked(cuStreamCreate(&stream, CU_STREAM_NON_BLOCKING));
    std::cout << "payload_bytes,median_ms,payload_gbps\n";
    for (size_t bytes : {4ULL << 20, 16ULL << 20, 128ULL << 20, 512ULL << 20, 1ULL << 30}) {
      CUdeviceptr src;
      void* dst;
      checked(cuMemAlloc(&src, bytes));
      checked(cuMemHostAlloc(&dst, bytes, 0));
      checked(cuMemsetD8(src, 0xa5, bytes));
      checked(cuCtxSynchronize());
      // A fixed warm-up is excluded; all recorded copies reset the destination.
      checked(cuMemcpyDtoHAsync(dst, src, bytes, stream));
      checked(cuStreamSynchronize(stream));
      std::vector<double> seconds;
      for (int repetition = 0; repetition < 5; ++repetition) {
        std::memset(dst, 0, bytes);
        auto start = std::chrono::steady_clock::now();
        checked(cuMemcpyDtoHAsync(dst, src, bytes, stream));
        checked(cuStreamSynchronize(stream));
        double elapsed = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        const auto* result = static_cast<unsigned char*>(dst);
        if (!std::all_of(result, result + bytes, [](auto value) { return value == 0xa5; }))
          throw std::runtime_error("D2H diagnostic correctness failure");
        seconds.push_back(elapsed);
      }
      std::sort(seconds.begin(), seconds.end());
      std::cout << bytes << ',' << 1000 * seconds[2] << ',' << bytes / seconds[2] / 1e9 << '\n';
      checked(cuMemFreeHost(dst));
      checked(cuMemFree(src));
    }
    checked(cuStreamDestroy(stream));
    checked(cuCtxDestroy(context));
    return 0;
  } catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
  }
}
