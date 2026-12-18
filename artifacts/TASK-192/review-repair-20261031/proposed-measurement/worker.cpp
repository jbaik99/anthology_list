// Trusted CUDA execution process. Never linked with submitted host code.
// Protocol: PREPARE + indices; RUN + bounded launch; INSPECT; QUIT.
// Bulk input/snapshot mappings exist only outside submitted kernel execution.
// Timing and pristine answers live in the separate, non-CUDA supervisor.
#include <cuda.h>
#include "../writeback_abi.cuh"
#include "uvm_guard/guard.h"
#include "transport.h"
#include "placement.h"
#include "control.h"
#include "copy_runs.h"
#include "mapped_host.h"
#include <algorithm>
#include <chrono>
#include <fstream>
#include <iomanip>
#include <limits>
#include <array>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include <unistd.h>
#include <sys/mman.h>

namespace {
constexpr size_t GUARD = 4096;
constexpr size_t SCRATCH = 256ULL << 20;
constexpr unsigned PAGE = 64;
constexpr size_t WAKE_BYTES = 4ULL << 20;
constexpr unsigned TOKENS = 8192;
ControlInput input;

void check(CUresult result) {
  if (result == CUDA_SUCCESS) return;
  const char* name = nullptr;
  cuGetErrorName(result, &name);
  throw std::runtime_error(name ? name : "CUDA failure");
}
void require(bool condition, const char* message) {
  if (!condition) throw std::runtime_error(message);
}
void read_bytes(void* pointer, size_t bytes) {
  input.bytes(pointer, bytes);
}

struct DeviceBuffer {
  CUdeviceptr allocation = 0, data = 0;
  size_t size;
  explicit DeviceBuffer(size_t bytes) : size(bytes) {
    check(cuMemAlloc(&allocation, size + 2 * GUARD));
    data = allocation + GUARD;
    reset();
  }
  void reset() {
    check(cuMemsetD8(allocation, 0xa5, GUARD));
    check(cuMemsetD8(data, 0, size));
    check(cuMemsetD8(data + size, 0xa5, GUARD));
  }
  bool guards() const {
    std::array<unsigned char, GUARD> bytes;
    for (auto ptr : {allocation, data + size}) {
      check(cuMemcpyDtoH(bytes.data(), ptr, GUARD));
      if (!std::all_of(bytes.begin(), bytes.end(), [](auto b) { return b == 0xa5; })) return false;
    }
    return true;
  }
  ~DeviceBuffer() { if (allocation) cuMemFree(allocation); }
};

struct Runtime {
  unsigned layers, width, pages = 0;
  int input_fd, snapshot_fd;
  size_t layer_bytes, pool_bytes, page_bytes;
  std::vector<std::unique_ptr<DeviceBuffer>> source[2];
  std::unique_ptr<DeviceBuffer> table[2], scratch[2], src_indices, dst_indices, wake_source;
  std::unique_ptr<HostBuffer> destination[2];
  std::unique_ptr<HostBuffer> wake_destination;
  std::unique_ptr<DeviceBuffer> link_source[2];
  std::unique_ptr<DeviceBuffer> wake_clock;
  unsigned wake_blocks = 0;
  std::string wake_pci;
  size_t link_bytes = 0;
  std::vector<uint64_t> pointers[2];
  std::vector<uint32_t> src_pages, dst_pages;
  std::array<int64_t, TOKENS> src_tokens{}, dst_tokens{};
  CUmodule modules[2]{};
  CUmodule wake_module{};
  CUfunction wake_kernel{};
  CUstream compute{}, copies{};
  CUevent ready[2]{}, finished[2]{};
  unsigned long copy_count = 0, chunk_count = 0;

  Runtime(unsigned l, unsigned d, const char* baseline, const char* candidate, int input, int snapshot)
      : layers(l), width(d), input_fd(input), snapshot_fd(snapshot), layer_bytes(size_t(TOKENS) * d * 2),
        pool_bytes(layer_bytes * l), page_bytes(size_t(PAGE) * l * d * 2) {
    require(l >= 1 && l <= 64 && d >= 256 && d <= 2048 && d % 256 == 0, "Bad geometry");
    check(cuModuleLoad(&modules[0], baseline));
    auto loaded = cuModuleLoad(&modules[1], candidate);
    if (loaded != CUDA_SUCCESS) throw std::runtime_error("CANDIDATE: device module cannot be loaded");
    for (int kv = 0; kv < 2; ++kv) {
      for (unsigned i = 0; i < layers; ++i) {
        source[kv].emplace_back(new DeviceBuffer(layer_bytes));
        pointers[kv].push_back(source[kv].back()->data);
      }
      table[kv].reset(new DeviceBuffer(layers * sizeof(uint64_t)));
      scratch[kv].reset(new DeviceBuffer(SCRATCH / 2));
      destination[kv].reset(new HostBuffer(pool_bytes));
    }
    src_indices.reset(new DeviceBuffer(TOKENS * sizeof(int64_t)));
    dst_indices.reset(new DeviceBuffer(TOKENS * sizeof(int64_t)));
    wake_source.reset(new DeviceBuffer(WAKE_BYTES));
    wake_destination.reset(new HostBuffer(WAKE_BYTES));
    check(cuModuleLoad(&wake_module, "/opt/hicache/wake.cubin"));
    check(cuModuleGetFunction(&wake_kernel, wake_module, "hicache_wake"));
    CUdevice wake_device;
    int sm_count = 0;
    check(cuCtxGetDevice(&wake_device));
    check(cuDeviceGetAttribute(&sm_count, CU_DEVICE_ATTRIBUTE_MULTIPROCESSOR_COUNT, wake_device));
    require(sm_count > 0 && sm_count <= 2048, "Bad SM count");
    wake_blocks = 2 * unsigned(sm_count);
    wake_clock.reset(new DeviceBuffer(size_t(wake_blocks) * 4 * sizeof(uint64_t)));
    char pci[32]{};
    check(cuDeviceGetPCIBusId(pci, sizeof(pci), wake_device));
    wake_pci = pci;

    check(cuStreamCreate(&compute, CU_STREAM_NON_BLOCKING));
    check(cuStreamCreate(&copies, CU_STREAM_NON_BLOCKING));
    for (unsigned slot = 0; slot < 2; ++slot) {
      check(cuEventCreate(&ready[slot], CU_EVENT_DISABLE_TIMING));
      check(cuEventCreate(&finished[slot], CU_EVENT_DISABLE_TIMING));
    }
    check(cuCtxSynchronize());
  }

  void wake() {
    // Proposed fixed-work steady-state preparation. Every module gets exactly
    // 160 identical batches on separate buffers; no timed function is invoked.
    // 160 * (4 MiB CE + 4 * 4 MiB SM) = 3.125 GiB of host writes per ARM.
    // This is an unmeasured repair hypothesis, not evidence of stable clocks.
    CUdeviceptr source = wake_source->data, destination = wake_destination->device;
    CUdeviceptr clock_data = wake_clock->data;
    size_t vectors = WAKE_BYTES / 16;
    void* arguments[] = {&source, &destination, &vectors, &clock_data};
    const auto started = std::chrono::steady_clock::now();
    for (unsigned batch = 0; batch < 160; ++batch) {
      check(cuMemsetD8Async(source, 0x5a, WAKE_BYTES, compute));
      check(cuStreamSynchronize(compute));
      check(cuMemcpyDtoHAsync(wake_destination->data, source, WAKE_BYTES, copies));
      check(cuStreamSynchronize(copies));
      for (unsigned pass = 0; pass < 4; ++pass)
        check(cuLaunchKernel(wake_kernel, wake_blocks, 1, 1, 256, 1, 1, 0,
                             compute, arguments, nullptr));
      check(cuStreamSynchronize(compute));
    }
    const double elapsed_ms = std::chrono::duration<double, std::milli>(
        std::chrono::steady_clock::now() - started).count();
    // GPU clocks below are diagnostics only. The primary latency clock and pristine
    // references remain in the separate CPU supervisor, unchanged.
    std::vector<uint64_t> clock_samples(size_t(wake_blocks) * 4);
    check(cuMemcpyDtoH(clock_samples.data(), clock_data, clock_samples.size() * sizeof(uint64_t)));
    double low = std::numeric_limits<double>::infinity(), high = 0;
    unsigned valid = 0;
    for (unsigned block = 0; block < wake_blocks; ++block) {
      const uint64_t* p = clock_samples.data() + 4 * block;
      if (p[2] <= p[0] || p[3] <= p[1]) continue;
      const double effective_mhz = double(p[2] - p[0]) * 1000 / double(p[3] - p[1]);
      low = std::min(low, effective_mhz);
      high = std::max(high, effective_mhz);
      ++valid;
    }
    std::string speed, width, quota, period;
    std::ifstream speed_file("/sys/bus/pci/devices/" + wake_pci + "/current_link_speed");
    std::ifstream width_file("/sys/bus/pci/devices/" + wake_pci + "/current_link_width");
    std::getline(speed_file, speed);
    std::getline(width_file, width);
    std::ifstream quota_file("/sys/fs/cgroup/cpu.max");
    quota_file >> quota >> period;
    std::ifstream stats("/sys/fs/cgroup/cpu.stat");
    const bool stats_available = stats.good();
    std::string key;
    uint64_t value = 0, throttled = 0, throttled_usec = 0;
    while (stats >> key >> value) {
      if (key == "nr_throttled") throttled = value;
      if (key == "throttled_usec") throttled_usec = value;
    }
    std::cerr << "WAKE_SAMPLE {\"batches\":160,\"blocks\":" << wake_blocks
              << ",\"host_bytes\":" << 160ULL * 5 * WAKE_BYTES
              << ",\"elapsed_ms\":" << elapsed_ms
              << ",\"effective_sm_clock_samples\":" << valid
              << ",\"effective_sm_mhz_min\":";
    if (valid) std::cerr << low; else std::cerr << "null";
    std::cerr << ",\"effective_sm_mhz_max\":";
    if (valid) std::cerr << high; else std::cerr << "null";
    std::cerr << ",\"pcie_speed\":" << std::quoted(speed)
              << ",\"pcie_width\":" << std::quoted(width)
              << ",\"cpu_quota\":" << std::quoted(quota)
              << ",\"cpu_period\":" << std::quoted(period)
              << ",\"cpu_stats_available\":" << (stats_available ? "true" : "false")
              << ",\"nr_throttled\":" << throttled
              << ",\"throttled_usec\":" << throttled_usec << "}\n";
  }

  void prepare(unsigned count) {
    require(count <= 128, "Bad page count");
    pages = count;
    src_pages.resize(pages);
    dst_pages.resize(pages);
    read_bytes(src_pages.data(), pages * sizeof(uint32_t));
    read_bytes(dst_pages.data(), pages * sizeof(uint32_t));
    std::array<bool, 128> seen{};
    src_tokens.fill(-1);
    dst_tokens.fill(-1);
    for (unsigned p = 0; p < pages; ++p) {
      require(src_pages[p] < 128 && dst_pages[p] < 128 && !seen[dst_pages[p]], "Bad mapping");
      seen[dst_pages[p]] = true;
      for (unsigned t = 0; t < PAGE; ++t) {
        src_tokens[p * PAGE + t] = src_pages[p] * PAGE + t;
        dst_tokens[p * PAGE + t] = dst_pages[p] * PAGE + t;
      }
    }
    // The process-local UVM guard excludes ordinary host allocations from GPU
    // access. Only explicitly CUDA-mapped destination buffers are exposed.
    TransportMapping input(input_fd, 4 * pool_bytes, false);
    size_t offset = 0;
    for (int kv = 0; kv < 2; ++kv) {
      for (auto& layer : source[kv]) {
        layer->reset();
        check(cuMemcpyHtoD(layer->data, input.data + offset, layer_bytes));
        offset += layer_bytes;
      }
    }
    for (int kv = 0; kv < 2; ++kv) {
      destination[kv]->reset_guards();
      std::memcpy(destination[kv]->data, input.data + offset, pool_bytes);
      offset += pool_bytes;
      table[kv]->reset();
      check(cuMemcpyHtoD(table[kv]->data, pointers[kv].data(), layers * sizeof(uint64_t)));
      scratch[kv]->reset();
    }
    src_indices->reset();
    dst_indices->reset();
    check(cuMemcpyHtoD(src_indices->data, src_tokens.data(), sizeof(src_tokens)));
    check(cuMemcpyHtoD(dst_indices->data, dst_tokens.data(), sizeof(dst_tokens)));
    check(cuCtxSynchronize());
  }

  void report_placement() const {
    std::cerr << "DESTINATION_NUMA {\"allocation\":\"mmap_first_touch_then_cuda_register\",\"k\":" << placement::sample_nodes(destination[0]->data, pool_bytes)
              << ",\"v\":" << placement::sample_nodes(destination[1]->data, pool_bytes) << "}\n";
  }

  // Trusted contiguous-copy diagnostic; not a submission plan form.
  void link_prepare(unsigned count) {
    require(count >= 1 && count <= 128, "Bad contiguous-copy size");
    const size_t bytes = count * page_bytes;
    for (int kv = 0; kv < 2; ++kv) {
      if (!link_source[kv] || link_bytes != bytes) link_source[kv].reset(new DeviceBuffer(bytes));
      check(cuMemsetD8(link_source[kv]->data, 0xa5, bytes));
      std::memset(destination[kv]->data, 0, pool_bytes);
      destination[kv]->reset_guards();
    }
    link_bytes = bytes;
    check(cuCtxSynchronize());
  }
  void link_run() {
    require(link_bytes != 0, "Missing contiguous-copy preparation");
    for (int kv = 0; kv < 2; ++kv)
      check(cuMemcpyDtoHAsync(destination[kv]->data, link_source[kv]->data, link_bytes, copies));
    check(cuCtxSynchronize());
    std::cout << "DONE\n" << std::flush;
  }
  bool link_inspect() const {
    bool valid = true;
    for (int kv = 0; kv < 2; ++kv) {
      auto* data = destination[kv]->data;
      valid = valid && std::all_of(data, data + link_bytes, [](auto b) { return b == 0xa5; })
          && std::all_of(data + link_bytes, data + pool_bytes, [](auto b) { return b == 0; })
          && destination[kv]->guards() && link_source[kv]->guards();
    }
    return valid;
  }
  void link_release() {
    for (auto& source : link_source) source.reset();
    link_bytes = 0;
  }

  void run(unsigned module, unsigned form, unsigned blocks, unsigned threads,
           unsigned chunk, unsigned slots, const std::string& entry) {
    require(module <= 1 && form <= 1 && blocks >= 1 && blocks <= 65535 &&
            threads >= 32 && threads <= 1024 && threads % 32 == 0, "Bad launch");
    require(slots >= 1 && slots <= 2 && chunk >= 1 && chunk <= 128, "Bad pipeline");
    require(!form || 2ULL * slots * chunk * page_bytes <= SCRATCH, "Scratch limit");
    copy_count = chunk_count = 0;
    CUfunction function;
    check(cuModuleGetFunction(&function, modules[module], entry.c_str()));
    WritebackArgs a{};
    a.src_k_layers = reinterpret_cast<const uint64_t*>(table[0]->data);
    a.src_v_layers = reinterpret_cast<const uint64_t*>(table[1]->data);
    a.dst_k = reinterpret_cast<uint16_t*>(destination[0]->device);
    a.dst_v = reinterpret_cast<uint16_t*>(destination[1]->device);
    a.src_indices = reinterpret_cast<const int64_t*>(src_indices->data);
    a.dst_indices = reinterpret_cast<const int64_t*>(dst_indices->data);
    a.layers = layers; a.width = width; a.pages = pages;
    a.items_per_warp = (pages * PAGE + blocks * (threads / 32) - 1) / (blocks * (threads / 32));
    auto launch = [&] {
      void* arguments[] = {&a};
      check(cuLaunchKernel(function, blocks, 1, 1, threads, 1, 1, 0, compute, arguments, nullptr));
    };
    if (pages && !form) {
      a.chunk_pages = pages;
      launch();
      chunk_count = 1;
    } else if (pages) {
      size_t slot_bytes = SCRATCH / (2 * slots);
      bool used[2] = {false, false};
      for (unsigned first = 0; first < pages; first += chunk) {
        unsigned slot = chunk_count % slots;
        if (used[slot]) check(cuStreamWaitEvent(compute, finished[slot], 0));
        a.first_page = first;
        a.chunk_pages = std::min(chunk, pages - first);
        a.scratch_k = reinterpret_cast<uint16_t*>(scratch[0]->data + slot * slot_bytes);
        a.scratch_v = reinterpret_cast<uint16_t*>(scratch[1]->data + slot * slot_bytes);
        launch();
        check(cuEventRecord(ready[slot], compute));
        check(cuStreamWaitEvent(copies, ready[slot], 0));
        // Both descriptor construction and API submission remain INSIDE timing.
        copy_runs(dst_pages, first, a.chunk_pages,
                  [&](unsigned offset, unsigned destination_page, unsigned length) {
          for (int kv = 0; kv < 2; ++kv) {
            auto* dst = destination[kv]->data + size_t(destination_page) * page_bytes;
            CUdeviceptr src = scratch[kv]->data + slot * slot_bytes + offset * page_bytes;
            check(cuMemcpyDtoHAsync(dst, src, length * page_bytes, copies));
            ++copy_count;
          }
        });
        check(cuEventRecord(finished[slot], copies));
        used[slot] = true;
        ++chunk_count;
      }
    }
    // Same context that submitted the candidate, including both streams.
    check(cuCtxSynchronize());
    std::cout << "DONE\n" << std::flush;
  }

  void inspect() {
    check(cuCtxSynchronize());
    bool valid = src_indices->guards() && dst_indices->guards();
    std::array<int64_t, TOKENS> indices;
    check(cuMemcpyDtoH(indices.data(), src_indices->data, sizeof(indices)));
    valid = valid && indices == src_tokens;
    check(cuMemcpyDtoH(indices.data(), dst_indices->data, sizeof(indices)));
    valid = valid && indices == dst_tokens;
    for (int kv = 0; kv < 2; ++kv) {
      valid = valid && destination[kv]->guards() && scratch[kv]->guards() && table[kv]->guards();
      std::vector<uint64_t> actual(layers);
      check(cuMemcpyDtoH(actual.data(), table[kv]->data, layers * sizeof(uint64_t)));
      valid = valid && actual == pointers[kv];
      for (auto& layer : source[kv]) valid = valid && layer->guards();
    }
    // Snapshot all destination bytes; the supervisor performs the actual oracle.
    TransportMapping snapshot(snapshot_fd, 4 * pool_bytes, true);
    size_t offset = 0;
    for (int kv = 0; kv < 2; ++kv) {
      std::memcpy(snapshot.data + offset, destination[kv]->data, pool_bytes);
      offset += pool_bytes;
    }
    for (int kv = 0; kv < 2; ++kv) {
      for (auto& layer : source[kv]) {
        check(cuMemcpyDtoH(snapshot.data + offset, layer->data, layer_bytes));
        offset += layer_bytes;
      }
    }
    std::cout << "SNAPSHOT " << valid << " " << copy_count << " " << chunk_count << "\n" << std::flush;
  }
};
#include "memory_probe.h"
}  // namespace

extern "C" int hicache_worker_main(int argc, char** argv) {
  bool candidate_phase = false;
  try {
    const bool probing = argc == 3 && std::string(argv[1]) == "--memory-probe";
    require(probing || argc == 7, "Expected geometry, modules and transport FDs, or memory probe");
    require(geteuid() != 0, "Worker must not run as root");
    check(cuInit(0));
    int count;
    check(cuDeviceGetCount(&count));
    require(count == 1, "Exactly one visible GPU is required");
    CUdevice device;
    check(cuDeviceGet(&device, 0));
    int pageable, host_tables, mapped, major, minor;
    check(cuDeviceGetAttribute(&pageable, CU_DEVICE_ATTRIBUTE_PAGEABLE_MEMORY_ACCESS, device));
    check(cuDeviceGetAttribute(&host_tables, CU_DEVICE_ATTRIBUTE_PAGEABLE_MEMORY_ACCESS_USES_HOST_PAGE_TABLES, device));
    check(cuDeviceGetAttribute(&mapped, CU_DEVICE_ATTRIBUTE_CAN_MAP_HOST_MEMORY, device));
    check(cuDeviceGetAttribute(&major, CU_DEVICE_ATTRIBUTE_COMPUTE_CAPABILITY_MAJOR, device));
    check(cuDeviceGetAttribute(&minor, CU_DEVICE_ATTRIBUTE_COMPUTE_CAPABILITY_MINOR, device));
    char name[256], pci[64];
    int driver_version;
    size_t total_memory;
    check(cuDeviceGetName(name, sizeof(name), device));
    check(cuDeviceGetPCIBusId(pci, sizeof(pci), device));
    placement::Policy policy(pci);
    std::cerr << "PLACEMENT " << policy.json() << "\n";
    check(cuDriverGetVersion(&driver_version));
    check(cuDeviceTotalMem(&total_memory, device));
    std::cerr << "DEVICE name=" << name << " pci=" << pci << " driver=" << driver_version
              << " memory_bytes=" << total_memory << " pageable_access=" << pageable
              << " host_page_tables=" << host_tables << " mapped_host=" << mapped
              << " uid=" << geteuid() << "\n";
    // Attribute 88 can describe node capability even after our UVM VA spaces
    // have disabled access. The mediated per-FD query is authoritative here.
    require(host_tables == 0, "ENV: ATS host-page-table access is unsupported");
    require(mapped && major == 9 && minor == 0, "ENV: mapped-host SM90 GPU required");
    require(std::string(name).find("H100") != std::string::npos, "ENV: H100 required");
    CUcontext context;
    check(cuCtxCreate(&context, CU_CTX_MAP_HOST | CU_CTX_SCHED_SPIN, device));
    if (hicache_uvm_guard_verify() != 0) {
      std::cerr << "ENV_UNSUPPORTED: " << hicache_uvm_guard_status_json() << "\n";
      return 78;
    }
    std::cerr << "UVM_GUARD " << hicache_uvm_guard_status_json() << "\n";
    if (probing) return memory_probe(argv[2]);
    {
      Runtime runtime(std::stoul(argv[1]), std::stoul(argv[2]), argv[3], argv[4],
                      std::stoi(argv[5]), std::stoi(argv[6]));
      std::cout << "READY guarded 0 " << name << "\n" << std::flush;
      std::string line;
      bool prepared = false, completed = false;
      bool placement_reported = false;
      bool armed = false;
      while (input.line(line, armed)) {
        std::istringstream command(line);
        std::string op, extra;
        command >> op;
        if (armed) require(op == "RUN" || op == "LINK_RUN" || op == "PING", "Bad armed operation");
        armed = false;
        if (op == "ARM") {
          require(!(command >> extra), "Bad ARM");
          candidate_phase = false;
          runtime.wake();
          armed = true;
          std::cout << "ARMED\n" << std::flush;
        } else if (op == "PIN") {
          int cpu;
          cpu_set_t allowed, selected;
          CPU_ZERO(&allowed); CPU_ZERO(&selected);
          require(bool(command >> cpu) && !(command >> extra) && cpu >= 0 && cpu < CPU_SETSIZE, "Bad PIN");
          require(sched_getaffinity(0, sizeof(allowed), &allowed) == 0 && CPU_ISSET(cpu, &allowed), "CPU not allowed");
          CPU_SET(cpu, &selected);
          require(sched_setaffinity(0, sizeof(selected), &selected) == 0, "CPU pin failed");
          std::cout << "PINNED\n" << std::flush;
        } else if (op == "PREPARE") {
          unsigned pages;
          require(bool(command >> pages) && !(command >> extra), "Bad PREPARE");
          candidate_phase = false;
          runtime.prepare(pages);
          if (!placement_reported) { runtime.report_placement(); placement_reported = true; }
          prepared = true; completed = false;
          // The input mapping has already been unmapped before this receipt.
          std::cout << "PREPARED\n" << std::flush;
        } else if (op == "RUN") {
          unsigned module, form, blocks, threads, chunk, slots;
          std::string entry;
          require(prepared && !completed, "RUN requires a fresh PREPARE");
          require(bool(command >> module >> form >> blocks >> threads >> chunk >> slots >> entry)
                  && !(command >> extra), "Bad RUN");
          candidate_phase = module == 1;
          runtime.run(module, form, blocks, threads, chunk, slots, entry);
          completed = true;
        } else if (op == "INSPECT") {
          require(completed, "INSPECT requires completed RUN");
          runtime.inspect();
          prepared = completed = false;
        } else if (op == "QUIT") {
          break;
        } else if (op == "LINK_PREPARE") {
          unsigned count;
          require(bool(command >> count) && !(command >> extra), "Bad LINK_PREPARE");
          candidate_phase = false;
          prepared = completed = false;
          runtime.link_prepare(count);
          std::cout << "PREPARED\n" << std::flush;
        } else if (op == "LINK_RUN") {
          require(!(command >> extra), "Bad LINK_RUN");
          runtime.link_run();
        } else if (op == "LINK_INSPECT") {
          require(!(command >> extra), "Bad LINK_INSPECT");
          std::cout << "LINK_VALID " << runtime.link_inspect() << "\n" << std::flush;
        } else if (op == "LINK_RELEASE") {
          require(!(command >> extra), "Bad LINK_RELEASE");
          runtime.link_release();
          std::cout << "RELEASED\n" << std::flush;
        } else if (op == "PING") {
          require(!(command >> extra), "Bad PING");
          std::cout << "PONG\n" << std::flush;
        } else throw std::runtime_error("Bad operation");
      }
    }
    check(cuCtxDestroy(context));
    return 0;
  } catch (const std::exception& error) {
    std::cerr << (candidate_phase ? "CANDIDATE: " : "ENV: ") << error.what() << "\n";
    return candidate_phase ? 2 : 3;
  }
}
