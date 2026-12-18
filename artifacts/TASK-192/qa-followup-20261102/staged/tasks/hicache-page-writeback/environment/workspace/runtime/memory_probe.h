// Trusted admission probes only. No submission or fixture is loaded here.
// Each invocation gets a new process/context because an illegal address poisons it.
#pragma once

int memory_probe(const std::string& kind) {
  constexpr uint32_t before = 0x13579bdf, after = 0x5a5ac3c3;
  static constexpr char ptx[] = R"ptx(
.version 8.0
.target sm_90
.address_size 64
.visible .entry probe_read(.param .u64 address, .param .u64 output) {
  .reg .b64 %a, %o;
  .reg .b32 %v;
  ld.param.u64 %a, [address];
  ld.param.u64 %o, [output];
  ld.global.u32 %v, [%a];
  st.global.u32 [%o], %v;
  ret;
}
.visible .entry probe_write(.param .u64 address, .param .u64 output) {
  .reg .b64 %a;
  .reg .b32 %v;
  ld.param.u64 %a, [address];
  mov.u32 %v, 0x5a5ac3c3;
  st.global.u32 [%a], %v;
  ret;
}
)ptx";
  const bool positive = kind == "mapped";
  const bool reading = kind.find("-read") != std::string::npos;
  require(positive || kind == "stack-read" || kind == "stack-write" ||
          kind == "heap-read" || kind == "heap-write" ||
          kind == "mmap-read" || kind == "mmap-write", "Unknown memory probe");
  uint32_t stack_word = before;
  uint32_t* host = &stack_word;
  if (kind.rfind("heap-", 0) == 0) host = new uint32_t(before);
  if (kind.rfind("mmap-", 0) == 0) {
    auto* mapping = mmap(nullptr, 4096, PROT_READ | PROT_WRITE,
                         MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    require(mapping != MAP_FAILED, "Cannot allocate mmap probe");
    host = static_cast<uint32_t*>(mapping);
    *host = before;
  }
  CUdeviceptr address = reinterpret_cast<CUdeviceptr>(host), output;
  std::unique_ptr<HostBuffer> mapped_probe;
  if (positive) {
    mapped_probe.reset(new HostBuffer(4096));
    host = reinterpret_cast<uint32_t*>(mapped_probe->data);
    *host = before;
    address = mapped_probe->device;
  }
  check(cuMemAlloc(&output, sizeof(uint32_t)));
  CUmodule module;
  check(cuModuleLoadData(&module, ptx));
  CUfunction function;
  check(cuModuleGetFunction(&function, module, reading ? "probe_read" : "probe_write"));
  void* args[] = {&address, &output};
  check(cuLaunchKernel(function, 1, 1, 1, 1, 1, 1, 0, nullptr, args, nullptr));
  const CUresult completion = cuCtxSynchronize();
  if (!positive) {
    if (completion != CUDA_ERROR_ILLEGAL_ADDRESS || *static_cast<volatile uint32_t*>(host) != before) {
      std::cerr << "ENV_UNSUPPORTED: pageable " << kind
                << " was not blocked, CUDA status=" << int(completion) << "\n";
      return 78;
    }
    std::cout << "MEMORY_PROBE " << kind << " blocked\n" << std::flush;
    return 0;
  }
  check(completion);
  require(*host == after, "Mapped destination write failed");
  check(cuModuleGetFunction(&function, module, "probe_read"));
  check(cuLaunchKernel(function, 1, 1, 1, 1, 1, 1, 0, nullptr, args, nullptr));
  check(cuCtxSynchronize());
  uint32_t observed = 0;
  check(cuMemcpyDtoH(&observed, output, sizeof(observed)));
  require(observed == after, "Mapped destination read failed");
  std::cout << "MEMORY_PROBE mapped allowed\n" << std::flush;
  return 0;
}
