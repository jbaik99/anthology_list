// Adapted from Kartik's process-local UVM guard; attribution in PROVENANCE.md.
// Original Git blob: 8090c373384ef30bdb96c39c32e574f1a54ef261. See PROVENANCE.md.
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include "guard.h"

#if !defined(__linux__) || !defined(__x86_64__)
#error "The audited UVM guard supports native Linux x86_64 only"
#endif

#include <cerrno>
#include <cstdarg>
#include <cstdlib>
#include <cstring>
#include <dirent.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <limits.h>
#include <link.h>
#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <mutex>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <sys/ioctl.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#include <unistd.h>
#include <vector>

// seccomp_data.instruction_pointer is the address following x86_64 syscall.
// An assembly label fixes the exact site independently of compiler inlining.
asm(".text\n"
    ".p2align 4\n"
    ".globl hicache_uvm_initializer_syscall\n"
    ".hidden hicache_uvm_initializer_syscall\n"
    ".type hicache_uvm_initializer_syscall,@function\n"
    "hicache_uvm_initializer_syscall:\n"
    "mov $16, %eax\n"
    "syscall\n"
    ".globl hicache_uvm_initializer_return_site\n"
    ".hidden hicache_uvm_initializer_return_site\n"
    "hicache_uvm_initializer_return_site:\n"
    "ret\n"
    ".size hicache_uvm_initializer_syscall, .-hicache_uvm_initializer_syscall\n");
extern "C" const unsigned char hicache_uvm_initializer_return_site[];
static_assert(SYS_ioctl == 16, "Assembly trampoline must match native ioctl");

namespace hicache_uvm_guard_detail {
int install_filter() noexcept {
  const auto site = reinterpret_cast<std::uintptr_t>(hicache_uvm_initializer_return_site);
  const sock_filter instructions[] = {
      BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(seccomp_data, arch)),
      BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, AUDIT_ARCH_X86_64, 1, 0),
      BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
      BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(seccomp_data, nr)),
      BPF_JUMP(BPF_JMP | BPF_JSET | BPF_K, 0x40000000U, 0, 1),
      BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
      BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_ioctl, 1, 0),
      BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
      // ioctl's kernel command is unsigned int. Upper argument bits must not
      // turn the same initialization command into a seccomp bypass.
      BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(seccomp_data, args[1])),
      BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, initialize_command, 1, 0),
      BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
      BPF_STMT(BPF_LD | BPF_W | BPF_ABS,
               offsetof(seccomp_data, instruction_pointer)),
      BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, static_cast<std::uint32_t>(site), 1, 0),
      BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
      BPF_STMT(BPF_LD | BPF_W | BPF_ABS,
               offsetof(seccomp_data, instruction_pointer) + 4),
      BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, static_cast<std::uint32_t>(site >> 32), 1, 0),
      BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
      BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
  };
  sock_fprog program{static_cast<unsigned short>(sizeof(instructions) / sizeof(instructions[0])),
                     const_cast<sock_filter *>(instructions)};
  if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0) return -1;
  const long result = syscall(SYS_seccomp, SECCOMP_SET_MODE_FILTER,
                              SECCOMP_FILTER_FLAG_TSYNC, &program);
  if (result == 0) return 0;
  // TSYNC may return the TID of a thread that prevented synchronization.
  if (result > 0) errno = EBUSY;
  return -1;
}
} // namespace hicache_uvm_guard_detail

namespace {
using namespace hicache_uvm_guard_detail;
constexpr const char *mps_directory = "/proc/self/fd/-1/hicache-mps-disabled";

struct ModuleIdentity {
  std::string version, srcversion, build_note_hex;
};
struct Receipt {
  std::uint64_t input_flags, enforced_flags;
  bool after_startup;
  bool context_rechecked = false;
};
struct Lease {
  int fd;
  std::size_t receipt;
};
struct State {
  std::mutex mutex;
  std::mutex verification_mutex;
  bool started = false, verified = false, failed = false;
  dev_t uvm_device = 0;
  ModuleIdentity nvidia, uvm;
  const DriverAdapter *adapter = nullptr;
  const char *module_flavor = nullptr;
  std::string proc_version, error, libcuda_path;
  int cuda_api_version = 0;
  std::vector<int> pageable_attributes, host_page_table_attributes;
  std::vector<Receipt> receipts;
  std::vector<Lease> startup_leases;
};
State &state() {
  static State value;
  return value;
}

struct Fd {
  int value;
  explicit Fd(int fd) : value(fd) {}
  ~Fd() { if (value >= 0) close(value); }
  Fd(const Fd &) = delete;
  int release() { const int fd = value; value = -1; return fd; }
};

std::string read_file(const std::string &path, bool optional = false) {
  Fd fd(open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW));
  if (fd.value < 0) {
    if (optional && errno == ENOENT) return {};
    throw std::runtime_error("Cannot read loaded-driver identity: " + path);
  }
  std::string result;
  char buffer[1024];
  for (;;) {
    const auto count = read(fd.value, buffer, sizeof(buffer));
    if (count < 0 && errno == EINTR) continue;
    if (count < 0) throw std::runtime_error("Driver identity read failed: " + path);
    if (count == 0) break;
    if (result.size() + static_cast<std::size_t>(count) > 65536)
      throw std::runtime_error("Driver identity exceeds bound: " + path);
    result.append(buffer, static_cast<std::size_t>(count));
  }
  return result;
}
std::string trim(std::string value) {
  while (!value.empty() && (value.back() == '\n' || value.back() == '\r' || value.back() == ' '))
    value.pop_back();
  return value;
}
std::string hex(const std::string &bytes) {
  static constexpr char digits[] = "0123456789abcdef";
  std::string result;
  for (const unsigned char byte : bytes) {
    result.push_back(digits[byte >> 4]); result.push_back(digits[byte & 15]);
  }
  return result;
}
ModuleIdentity module_identity(const char *name) {
  const std::string base = std::string("/sys/module/") + name;
  ModuleIdentity identity{trim(read_file(base + "/version")),
                          trim(read_file(base + "/srcversion")),
                          hex(read_file(base + "/notes/.note.gnu.build-id", true))};
  if (!driver_adapter(identity.version.c_str(), identity.version.c_str()) || identity.srcversion.empty())
    throw std::runtime_error("Unsupported loaded module identity: " + std::string(name) +
        "; observed_version=" + identity.version + "; expected_version=audited exact driver" +
        "; observed_srcversion=" + identity.srcversion);
  return identity;
}
bool same_module(const ModuleIdentity &a, const ModuleIdentity &b) {
  return a.version == b.version && a.srcversion == b.srcversion &&
         a.build_note_hex == b.build_note_hex;
}
void require_single_thread() {
  DIR *directory = opendir("/proc/self/task");
  if (!directory) throw std::runtime_error("Cannot inspect bootstrap threads");
  unsigned int count = 0;
  while (const dirent *entry = readdir(directory))
    if (entry->d_name[0] != '.') ++count;
  closedir(directory);
  if (count != 1) throw std::runtime_error("UVM bootstrap must be single-threaded");
}
int find_early_runtime(dl_phdr_info *info, std::size_t, void *found) {
  const char *name = strrchr(info->dlpi_name, '/');
  name = name ? name + 1 : info->dlpi_name;
  if (strncmp(name, "libcuda", 7) == 0 || strncmp(name, "libnvidia", 9) == 0 ||
      strncmp(name, "libpython", 9) == 0) {
    *static_cast<bool *>(found) = true;
    return 1;
  }
  return 0;
}
void require_no_nvidia_fds() {
  std::set<unsigned int> majors;
  std::istringstream devices(read_file("/proc/devices"));
  std::string line;
  bool character = false;
  while (std::getline(devices, line)) {
    if (line == "Character devices:") { character = true; continue; }
    if (line == "Block devices:") { character = false; continue; }
    unsigned int number = 0; std::string name;
    std::istringstream fields(line);
    if (character && fields >> number >> name && name.rfind("nvidia", 0) == 0)
      majors.insert(number);
  }
  if (majors.empty()) throw std::runtime_error("Cannot identify NVIDIA character-device majors");
  DIR *directory = opendir("/proc/self/fd");
  if (!directory) throw std::runtime_error("Cannot inspect inherited file descriptors");
  bool unexpected = false;
  while (const dirent *entry = readdir(directory)) {
    if (entry->d_name[0] == '.') continue;
    char *end = nullptr;
    const long number = strtol(entry->d_name, &end, 10);
    if (!end || *end || number < 0 || number > INT_MAX) { unexpected = true; break; }
    struct stat info{};
    if (fstat(static_cast<int>(number), &info) != 0 ||
        (S_ISCHR(info.st_mode) && majors.count(major(info.st_rdev)))) {
      unexpected = true; break;
    }
  }
  closedir(directory);
  if (unexpected) throw std::runtime_error("Bootstrap inherited a NVIDIA descriptor or uninspectable FD");
}
std::string quote(const std::string &value) {
  static constexpr char digits[] = "0123456789abcdef";
  std::string result = "\"";
  for (const unsigned char ch : value) {
    if (ch == '"' || ch == '\\') { result.push_back('\\'); result.push_back(ch); }
    else if (ch < 32 || ch >= 127) {
      result += "\\u00"; result.push_back(digits[ch >> 4]); result.push_back(digits[ch & 15]);
    } else result.push_back(ch);
  }
  return result + '"';
}
std::string module_json(const ModuleIdentity &value) {
  return "{\"version\":" + quote(value.version) + ",\"srcversion\":" +
      quote(value.srcversion) + ",\"build_note_hex\":" + quote(value.build_note_hex) + "}";
}
std::string status_locked(const State &s) {
  std::ostringstream out;
  out << "{\"adapter\":" << quote(s.adapter ? s.adapter->version : "unselected")
      << ",\"adapter_source_commit\":" << quote(s.adapter ? s.adapter->source_commit : "")
      << ",\"module_flavor\":" << quote(s.module_flavor ? s.module_flavor : "unverified")
      << ",\"proprietary_package_sha256\":"
      << quote(s.module_flavor && std::strcmp(s.module_flavor, "proprietary") == 0
                   ? s.adapter->proprietary_package_sha256 : "")
      << ",\"started\":" << (s.started ? "true" : "false")
      << ",\"verified\":" << (s.verified && !s.failed ? "true" : "false")
      << ",\"failed\":" << (s.failed ? "true" : "false")
      << ",\"error\":" << quote(s.error)
      << ",\"nvidia\":" << module_json(s.nvidia)
      << ",\"nvidia_uvm\":" << module_json(s.uvm)
      << ",\"proc_driver_version\":" << quote(s.proc_version)
      << ",\"mps_pipe_directory\":" << quote(mps_directory)
      << ",\"libcuda_path\":" << quote(s.libcuda_path)
      << ",\"cuda_api_version\":" << s.cuda_api_version
      << ",\"uvm_device_major\":" << major(s.uvm_device)
      << ",\"uvm_device_minor\":" << minor(s.uvm_device)
      << ",\"devices\":[";
  for (std::size_t i = 0; i < s.pageable_attributes.size(); ++i) {
    if (i) out << ',';
    out << "{\"ordinal\":" << i << ",\"pageable_access_88\":" << s.pageable_attributes[i]
        << ",\"host_page_tables_100\":" << s.host_page_table_attributes[i] << '}';
  }
  out << "],\"initializations\":[";
  for (std::size_t i = 0; i < s.receipts.size(); ++i) {
    const auto &receipt = s.receipts[i];
    if (i) out << ',';
    out << "{\"receipt\":" << i + 1 << ",\"input_flags\":" << receipt.input_flags
        << ",\"enforced_flags\":" << receipt.enforced_flags
        << ",\"syscall_result\":0,\"nv_status\":0,\"pageable_access\":false"
        << ",\"after_startup\":" << (receipt.after_startup ? "true" : "false")
        << ",\"context_rechecked\":" << (receipt.context_rechecked ? "true" : "false") << '}';
  }
  out << "],\"startup_fd_leases\":" << s.startup_leases.size() << '}';
  return out.str();
}
[[noreturn]] void retire_locked(State &s, const char *reason) {
  s.failed = true; s.error = reason;
  const std::string message = "UVM guard retirement: " + status_locked(s) + "\n";
  const char *cursor = message.data(); std::size_t remaining = message.size();
  while (remaining) {
    const auto written = write(STDERR_FILENO, cursor, remaining);
    if (written < 0 && errno == EINTR) continue;
    if (written <= 0) break;
    cursor += written; remaining -= static_cast<std::size_t>(written);
  }
  _exit(78);
}
bool query_pageable(int fd) {
  Pageable query{};
  query.pageable = 0xff; query.rm_status = 0xffffffffU;
  return syscall(SYS_ioctl, fd, pageable_command, &query) == 0 &&
         query.rm_status == 0 && query.pageable == 0;
}
bool mps_is_excluded() {
  const char *directory = getenv("CUDA_MPS_PIPE_DIRECTORY");
  return directory && strcmp(directory, mps_directory) == 0;
}
} // namespace

extern "C" int hicache_uvm_guard_start() noexcept {
  auto &s = state();
  std::lock_guard<std::mutex> lock(s.mutex);
  try {
    if (s.started || s.failed) throw std::runtime_error("Guard start may run exactly once");
    require_single_thread();
    bool early_runtime = false;
    dl_iterate_phdr(find_early_runtime, &early_runtime);
    if (early_runtime) throw std::runtime_error("Python or NVIDIA runtime loaded before UVM guard");
    for (const char *key : {"LD_PRELOAD", "LD_AUDIT"}) {
      const char *value = getenv(key);
      if (value && *value) throw std::runtime_error("Unapproved dynamic-loader interposition");
    }
    s.nvidia = module_identity("nvidia");
    s.uvm = module_identity("nvidia_uvm");
    s.adapter = driver_adapter(s.nvidia.version.c_str(), s.uvm.version.c_str());
    if (!s.adapter) throw std::runtime_error("NVIDIA and UVM module versions do not match");
    s.proc_version = trim(read_file("/proc/driver/nvidia/version"));
    s.module_flavor = module_flavor(*s.adapter, s.proc_version);
    if (!s.module_flavor)
      throw std::runtime_error("Expected an audited NVIDIA module flavor and exact version banner");
    struct stat device{};
    if (stat("/dev/nvidia-uvm", &device) != 0 || !S_ISCHR(device.st_mode))
      throw std::runtime_error("Missing NVIDIA UVM character device");
    s.uvm_device = device.st_rdev;
    require_no_nvidia_fds();
    // This child-only impossible path cannot contain an external MPS endpoint.
    if (setenv("CUDA_MPS_PIPE_DIRECTORY", mps_directory, 1) != 0)
      throw std::runtime_error("Cannot exclude external CUDA MPS");
    if (install_filter() != 0)
      throw std::runtime_error("Cannot install initializer seccomp filter: errno=" + std::to_string(errno));
    s.started = true;
    return 0;
  } catch (const std::exception &error) {
    s.failed = true; s.error = error.what();
  } catch (...) { s.failed = true; s.error = "Unexpected UVM bootstrap failure"; }
  return -1;
}

// Exported by the bootstrap executable with -rdynamic. Only trusted executor
// CPU code runs in this process. BPF forbids every other initializer syscall site.
extern "C" int ioctl(int caller_fd, unsigned long command, ...) noexcept {
  va_list arguments; va_start(arguments, command);
  void *argument = va_arg(arguments, void *); va_end(arguments);
  if (static_cast<std::uint32_t>(command) != initialize_command)
    return static_cast<int>(syscall(SYS_ioctl, caller_fd, command, argument));
  auto &s = state();
  std::lock_guard<std::mutex> lock(s.mutex);
  try {
    if (!s.started || s.failed || !mps_is_excluded())
      retire_locked(s, "Initializer without active guard or MPS exclusion");
    Fd lease(fcntl(caller_fd, F_DUPFD_CLOEXEC, 3));
    struct stat info{};
    if (lease.value < 0 || fstat(lease.value, &info) != 0 ||
        !S_ISCHR(info.st_mode) || info.st_rdev != s.uvm_device)
      retire_locked(s, "Initializer FD is not the verified UVM character device");
    if (!argument) retire_locked(s, "Null UVM initialization request");
    auto *caller = static_cast<Initialize *>(argument);
    Initialize request{};
    const auto original_flags = caller->flags;
    if (!s.adapter || !enforce_flags(*s.adapter, original_flags, request.flags))
      retire_locked(s, "Unknown UVM initialization flags for audited adapter");
    request.rm_status = 0xffffffffU;
    const long result = hicache_uvm_initializer_syscall(lease.value, initialize_command, &request);
    if (result != 0 || request.rm_status != 0)
      retire_locked(s, "UVM initialize syscall or NVIDIA status failed");
    if (!query_pageable(lease.value))
      retire_locked(s, "Initialized UVM VA space still permits pageable access or query failed");
    s.receipts.push_back({original_flags, request.flags, s.verified});
    if (!s.verified) {
      s.startup_leases.push_back({lease.value, s.receipts.size() - 1});
      (void)lease.release();
    }
    caller->rm_status = request.rm_status; // Keep caller's input flags unchanged.
    return 0;
  } catch (const std::exception &error) { retire_locked(s, error.what()); }
  catch (...) { retire_locked(s, "Unexpected initializer mediation failure"); }
}

extern "C" int hicache_uvm_guard_verify() noexcept {
  auto &s = state();
  std::lock_guard<std::mutex> verification(s.verification_mutex);
  try {
    {
      std::lock_guard<std::mutex> lock(s.mutex);
      if (!s.started || s.failed) throw std::runtime_error("UVM guard is inactive or failed");
    }
    // CUDA queries may themselves initialize a VA space. Do not hold the
    // initializer mutex until all driver calls have completed.
    void *driver = dlopen("libcuda.so.1", RTLD_NOW | RTLD_NOLOAD);
    if (!driver) throw std::runtime_error("CUDA driver is not already loaded");
    struct DriverRef { void *value; ~DriverRef() { dlclose(value); } } reference{driver};
    using Attribute = int (*)(int *, int, int);
    using DeviceCount = int (*)(int *);
    using DeviceGet = int (*)(int *, int);
    using Current = int (*)(void **);
    auto attribute = reinterpret_cast<Attribute>(dlsym(driver, "cuDeviceGetAttribute"));
    auto device_count = reinterpret_cast<DeviceCount>(dlsym(driver, "cuDeviceGetCount"));
    auto device_get = reinterpret_cast<DeviceGet>(dlsym(driver, "cuDeviceGet"));
    auto current = reinterpret_cast<Current>(dlsym(driver, "cuCtxGetCurrent"));
    auto driver_api = reinterpret_cast<DeviceCount>(dlsym(driver, "cuDriverGetVersion"));
    Dl_info location{};
    if (!attribute || !device_count || !device_get || !current || !driver_api ||
        !dladdr(reinterpret_cast<void *>(attribute), &location) || !location.dli_fname)
      throw std::runtime_error("Cannot identify loaded CUDA driver entry points");
    char resolved[PATH_MAX];
    if (!realpath(location.dli_fname, resolved))
      throw std::runtime_error("Cannot resolve loaded libcuda path");
    void *context = nullptr; int count = 0, api_version = 0;
    if (current(&context) != 0 || !context || device_count(&count) != 0 ||
        count <= 0 || count > 1024 || driver_api(&api_version) != 0)
      throw std::runtime_error("Guard verification requires an initialized current CUDA context");
    std::vector<int> pageable, host_tables;
    for (int ordinal = 0; ordinal < count; ++ordinal) {
      int device = -1, uses_tables = -1, access = -1;
      if (device_get(&device, ordinal) != 0 || attribute(&uses_tables, 100, device) != 0 ||
          uses_tables != 0 || attribute(&access, 88, device) != 0)
        throw std::runtime_error("ATS exclusion or CUDA attribute query failed");
      pageable.push_back(access); host_tables.push_back(uses_tables);
    }
    const auto nvidia = module_identity("nvidia"), uvm = module_identity("nvidia_uvm");
    std::lock_guard<std::mutex> lock(s.mutex);
    if (s.failed || !same_module(nvidia, s.nvidia) || !same_module(uvm, s.uvm) ||
        !mps_is_excluded() || s.receipts.empty())
      throw std::runtime_error("Missing UVM receipts or changed driver/MPS identity");
    for (const auto &lease : s.startup_leases) {
      if (!query_pageable(lease.fd))
        throw std::runtime_error("Post-context UVM pageable-access recheck failed");
      s.receipts[lease.receipt].context_rechecked = true;
    }
    s.libcuda_path = resolved; s.cuda_api_version = api_version;
    s.pageable_attributes = std::move(pageable);
    s.host_page_table_attributes = std::move(host_tables);
    for (const auto &lease : s.startup_leases) close(lease.fd);
    s.startup_leases.clear();
    s.verified = true;
    return 0;
  } catch (const std::exception &error) {
    std::lock_guard<std::mutex> lock(s.mutex);
    s.failed = true; s.error = error.what();
  } catch (...) {
    std::lock_guard<std::mutex> lock(s.mutex);
    s.failed = true; s.error = "Unexpected UVM verification failure";
  }
  return -1;
}

extern "C" const char *hicache_uvm_guard_status_json() noexcept {
  try {
    static thread_local std::string snapshot;
    auto &s = state(); std::lock_guard<std::mutex> lock(s.mutex);
    snapshot = status_locked(s);
    return snapshot.c_str();
  } catch (...) { return "{\"failed\":true,\"error\":\"Cannot serialize guard status\"}"; }
}
