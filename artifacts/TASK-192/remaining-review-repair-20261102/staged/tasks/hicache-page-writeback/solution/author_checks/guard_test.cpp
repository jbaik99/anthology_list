// Adapted from Anthology PR #165; original blob 00d1e420ea5dcc79589dc21b0e6f2c1a95280131.
#include "../../environment/workspace/runtime/uvm_guard/guard.h"

#include <cerrno>
#include <csignal>
#include <cstdio>
#include <string>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

using namespace hicache_uvm_guard_detail;

bool check_adapters() {
  const char *versions[] = {"580.105.08", "580.126.09", "580.126.16", "580.159.03", "580.173.02", "580.178.04",
                            "595.71.05", "595.91.07", "610.43.02", "610.57.04"};
  for (const char *version : versions) {
    const auto *adapter = driver_adapter(version, version);
    const bool newer = std::strncmp(version, "610.", 4) == 0;
    const std::uint64_t disable = newer ? 4 : 1, mask = newer ? 7 : 3;
    if (!adapter || adapter->disable_access != disable || adapter->initialization_mask != mask)
      return false;
    for (std::uint64_t flags = 0; flags <= mask; ++flags) {
      std::uint64_t output = UINT64_MAX;
      if (!enforce_flags(*adapter, flags, output) || output != (flags | disable)) return false;
    }
    for (unsigned int bit = 0; bit < 64; ++bit) {
      const std::uint64_t unknown = std::uint64_t{1} << bit;
      if (unknown & mask) continue;
      std::uint64_t output = UINT64_MAX;
      if (enforce_flags(*adapter, mask | unknown, output) || output != UINT64_MAX) return false;
    }
    if (driver_adapter(nullptr, version) || driver_adapter(version, nullptr)) return false;
    for (const char *other : versions)
      if (std::strcmp(version, other) != 0 && driver_adapter(version, other)) return false;
  }
  const char *unsupported[] = {"", "580", "580.105.8", "580.105.08-extra", "580.105.09",
                               "580.126.9", "580.126.09-extra", "580.126.10",
                               "580.126.016", "580.126.16-extra", "580.126.17",
                               "580.159.3", "580.159.03-extra", "580.159.04",
                               "580.173.2", "580.173.02-extra", "580.173.03",
                               "580.178.4", "580.178.04-extra", "580.178.05",
                               "610.43.2", "610.43.02-extra", "610.43.03"};
  for (const char *version : unsupported)
    if (driver_adapter(version, version)) return false;
  return driver_adapter(nullptr, nullptr) == nullptr;
}

bool check_module_banners() {
  const std::string open = "NVRM version: NVIDIA UNIX Open Kernel Module for x86_64 ";
  const std::string proprietary = "NVRM version: NVIDIA UNIX x86_64 Kernel Module ";
  const char *versions[] = {"580.105.08", "580.126.09", "580.126.16", "580.159.03", "580.173.02", "580.178.04",
                            "595.71.05", "595.91.07", "610.43.02", "610.57.04"};
  for (const char *version : versions) {
    const auto *adapter = driver_adapter(version, version);
    if (!adapter) return false;
    for (const char *spacing : {"", " ", "\t"}) {
      const char *flavor = module_flavor(*adapter, open + spacing + version + "  Release Build\nGCC version: gcc");
      if (!flavor || std::strcmp(flavor, "open") != 0) return false;
    }
    const bool audited_proprietary = std::strcmp(version, "580.126.09") == 0 ||
                                     std::strcmp(version, "580.126.16") == 0 ||
                                     std::strcmp(version, "580.159.03") == 0 ||
                                     std::strcmp(version, "580.173.02") == 0 ||
                                     std::strcmp(version, "610.43.02") == 0;
    if (audited_proprietary != (adapter->proprietary_package_sha256 != nullptr)) return false;
    const char *flavor = module_flavor(*adapter, proprietary + " " + version + "  Fri Apr 24 2026\nGCC version: gcc");
    if (audited_proprietary ? (!flavor || std::strcmp(flavor, "proprietary") != 0) : flavor != nullptr)
      return false;
    for (const auto &prefix : {open, proprietary}) {
      const std::string malformed[] = {
          "", "metadata " + prefix + version + " build", prefix + version,
          prefix + version + "-extra build", prefix + version + "0 build",
          prefix + "unknown build " + version, prefix + "\n" + version + " build",
          prefix + "580.159.3 build", prefix + "610.43.2 build"};
      for (const auto &banner : malformed)
        if (module_flavor(*adapter, banner)) return false;
      for (const char *other : versions)
        if (std::strcmp(version, other) != 0 &&
            module_flavor(*adapter, prefix + other + " build " + version)) return false;
    }
  }
  return true;
}

int child_check(unsigned int mode) {
  if (install_filter() != 0) {
    std::fprintf(stderr, "initializer seccomp unavailable: errno=%d\n", errno);
    return 77;
  }
  Initialize request{};
  if (mode == 0)
    return hicache_uvm_initializer_syscall(-1, initialize_command, &request) == -EBADF ? 0 : 1;
  if (mode == 1) syscall(SYS_ioctl, -1, initialize_command, &request);
  if (mode == 2) syscall(SYS_ioctl, -1, (1ULL << 32) | initialize_command, &request);
  if (mode == 3) syscall(0x40000000U | SYS_getpid);
  return 1; // Every raw/compat bypass must terminate before this point.
}

int main() {
  if (!check_adapters() || !check_module_banners()) {
    std::puts("{\"result\":\"failed\",\"check\":\"driver_adapters_and_module_banners\"}");
    return 1;
  }
  rlimit no_core{0, 0};
  if (setrlimit(RLIMIT_CORE, &no_core) != 0) return 1;
  const char *names[] = {"trusted_site_ebadf", "raw_initializer_sigsys",
                         "upper_bits_initializer_sigsys", "x32_sigsys"};
  for (unsigned int mode = 0; mode < 4; ++mode) {
    const pid_t child = fork();
    if (child < 0) return 1;
    if (child == 0) _exit(child_check(mode));
    int status = 0;
    while (waitpid(child, &status, 0) < 0) if (errno != EINTR) return 1;
    if (WIFEXITED(status) && WEXITSTATUS(status) == 77) {
      std::printf("{\"result\":\"unsupported\",\"check\":\"%s\",\"reason\":\"seccomp installation unavailable\"}\n", names[mode]);
      return 77;
    }
    const bool passed = mode == 0 ? WIFEXITED(status) && WEXITSTATUS(status) == 0
                                 : WIFSIGNALED(status) && WTERMSIG(status) == SIGSYS;
    if (!passed) {
      std::printf("{\"result\":\"failed\",\"check\":\"%s\",\"wait_status\":%d}\n", names[mode], status);
      return 1;
    }
  }
  std::puts("{\"result\":\"passed\",\"checks\":[\"driver_adapters\",\"module_banners\",\"trusted_site_ebadf\",\"raw_initializer_sigsys\",\"upper_bits_initializer_sigsys\",\"x32_sigsys\"]}");
  return 0;
}
