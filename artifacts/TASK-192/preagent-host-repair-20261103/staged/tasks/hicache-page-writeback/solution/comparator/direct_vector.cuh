// Author comparison kernel. The complete page-major destination index is
// vectorized across width; source layers remain independent allocations.
extern "C" __global__ void direct_vector(WritebackArgs a) {
  const uint64_t vectors = a.width / 8;
  const uint64_t rows = uint64_t(a.pages) * 64 * a.layers;
  for (uint64_t i = uint64_t(blockIdx.x) * blockDim.x + threadIdx.x;
       i < rows * vectors; i += uint64_t(gridDim.x) * blockDim.x) {
    const uint64_t col = i % vectors;
    const uint64_t row = i / vectors;
    const uint64_t layer = row % a.layers;
    const uint64_t token = row / a.layers;
    const uint64_t src = uint64_t(a.src_indices[token]) * vectors + col;
    const uint64_t dst = (uint64_t(a.dst_indices[token]) * a.layers + layer) * vectors + col;
    const auto* k = reinterpret_cast<const uint4*>(a.src_k_layers[layer]);
    const auto* v = reinterpret_cast<const uint4*>(a.src_v_layers[layer]);
    reinterpret_cast<uint4*>(a.dst_k)[dst] = k[src];
    reinterpret_cast<uint4*>(a.dst_v)[dst] = v[src];
  }
}
