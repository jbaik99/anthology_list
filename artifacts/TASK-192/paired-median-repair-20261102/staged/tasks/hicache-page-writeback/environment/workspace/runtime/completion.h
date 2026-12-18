// Trusted host completion only. This helper contains no clock, score, module
// identity or input geometry. Every CUDA operation is submitted before entry.
#pragma once
#include <cuda.h>

namespace completion {
template<class Query, class Synchronize>
CUresult wait(CUstream compute, CUstream copies, Query query, Synchronize synchronize) {
  const CUstream streams[] = {compute, copies};
  bool finished[] = {false, false};
  while (!finished[0] || !finished[1]) {
    for (unsigned i = 0; i < 2; ++i) {
      if (finished[i]) continue;
      const CUresult result = query(streams[i]);
      if (result == CUDA_SUCCESS) finished[i] = true;
      else if (result != CUDA_ERROR_NOT_READY) return result;
    }
  }
  // Preserve the context-wide completion/error/visibility check. It remains
  // inside the supervisor's timed call, including any work outside these two
  // streams. A stream-query success can never replace the final barrier.
  return synchronize();
}

inline CUresult wait(CUstream compute, CUstream copies) {
  return wait(compute, copies, cuStreamQuery, cuCtxSynchronize);
}
} // namespace completion
