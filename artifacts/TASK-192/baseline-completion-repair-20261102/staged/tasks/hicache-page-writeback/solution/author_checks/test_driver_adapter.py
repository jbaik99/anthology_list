"""Native CPU test of driver admission; no CUDA or seccomp emulation."""
from pathlib import Path
import subprocess
import tempfile
import unittest

TASK = Path(__file__).resolve().parents[2]

SOURCE = r'''
#include "driver_adapter.h"
#include <string>
using namespace hicache_uvm_guard_detail;
int main() {
  const auto *adapter = driver_adapter("610.43.02", "610.43.02");
  if (!adapter || adapter->disable_access != 4 || adapter->initialization_mask != 7) return 1;
  if (!adapter->proprietary_package_sha256 || std::strcmp(adapter->proprietary_package_sha256,
      "4d53abaa1e0e1d502b40ecf145c831c331304adb9bdcb83293a0b393fb6d00d0")) return 2;
  const char *observed = "NVRM version: NVIDIA UNIX x86_64 Kernel Module  610.43.02  Tue May 19 11:18:18 UTC 2026\nGCC version: gcc version 13.3.0 (Ubuntu 13.3.0-6ubuntu2~24.04.1)";
  const char *flavor = module_flavor(*adapter, observed);
  if (!flavor || std::strcmp(flavor, "proprietary")) return 3;
  for (std::uint64_t input = 0; input <= 7; ++input) {
    std::uint64_t output = 0;
    if (!enforce_flags(*adapter, input, output) || output != (input | 4)) return 4;
  }
  for (unsigned bit = 3; bit < 64; ++bit) {
    std::uint64_t output = 0;
    if (enforce_flags(*adapter, std::uint64_t{1} << bit, output) || output) return 5;
  }
  for (const char *version : {"595.91.07", "610.57.04", "610.43.03", "610.43.2"}) {
    if (driver_adapter("610.43.02", version)) return 6;
    const auto *other = driver_adapter(version, version);
    if (other && module_flavor(*other, observed)) return 7;
  }
  const auto *other = driver_adapter("610.57.04", "610.57.04");
  if (!other || module_flavor(*other,
      "NVRM version: NVIDIA UNIX x86_64 Kernel Module  610.57.04  Release Build")) return 8;
  for (const char *bad : {
      "NVRM version: NVIDIA UNIX x86_64 Kernel Module  610.43.02-extra  Build",
      "NVRM version: NVIDIA UNIX x86_64 Kernel Module  unknown  610.43.02",
      "NVRM version: NVIDIA UNIX x86_64 Kernel Module  610.43.02"})
    if (module_flavor(*adapter, bad)) return 9;
  const auto *r580 = driver_adapter("580.173.02", "580.173.02");
  if (!r580 || r580->disable_access != 1 || r580->initialization_mask != 3 ||
      !r580->proprietary_package_sha256 || std::strcmp(r580->proprietary_package_sha256,
      "8d8eb9001e05a9a8a663d3d5d304feb64ef2844ee185ccdfd952786820f46e1b")) return 10;
  if (!module_flavor(*r580,
      "NVRM version: NVIDIA UNIX x86_64 Kernel Module  580.173.02  Release Build")) return 11;
  std::uint64_t r580_flags = 0;
  if (!enforce_flags(*r580, 2, r580_flags) || r580_flags != 3) return 12;
  if (driver_adapter("580.173.02", "580.173.03") ||
      module_flavor(*r580, "NVRM version: NVIDIA UNIX x86_64 Kernel Module  580.173.03  Build")) return 13;
  const auto *observed580 = driver_adapter("580.126.09", "580.126.09");
  if (!observed580 || observed580->disable_access != 1 || observed580->initialization_mask != 3 ||
      !observed580->proprietary_package_sha256 || std::strcmp(observed580->proprietary_package_sha256,
      "4cac53e48f8adff661d47c8788ed24059a248c9fd8098ceafd088a498986ec26")) return 14;
  if (!module_flavor(*observed580,
      "NVRM version: NVIDIA UNIX x86_64 Kernel Module  580.126.09  Release Build")) return 15;
  for (std::uint64_t flags = 0; flags <= 3; ++flags) {
    std::uint64_t output = 0;
    if (!enforce_flags(*observed580, flags, output) || output != (flags | 1)) return 16;
  }
  for (unsigned bit = 2; bit < 64; ++bit) {
    std::uint64_t output = 0;
    if (enforce_flags(*observed580, std::uint64_t{1} << bit, output) || output) return 17;
  }
  if (driver_adapter("580.126.09", "580.126.10") ||
      module_flavor(*observed580, "NVRM version: NVIDIA UNIX x86_64 Kernel Module  580.126.10 Build")) return 18;
  const auto *current580 = driver_adapter("580.126.16", "580.126.16");
  if (!current580 || current580->disable_access != 1 || current580->initialization_mask != 3 ||
      !current580->proprietary_package_sha256 || std::strcmp(current580->proprietary_package_sha256,
      "488cee29d044db7363ef0e2fe16ad360351e9ccc0a050dbdd1b588e380165bc8")) return 19;
  for (const char *prefix : {"NVRM version: NVIDIA UNIX x86_64 Kernel Module  ",
                             "NVRM version: NVIDIA UNIX Open Kernel Module for x86_64  "})
    if (!module_flavor(*current580, std::string(prefix) + "580.126.16 Release Build")) return 20;
  for (std::uint64_t flags = 0; flags <= 3; ++flags) {
    std::uint64_t output = 0;
    if (!enforce_flags(*current580, flags, output) || output != (flags | 1)) return 21;
  }
  for (unsigned bit = 2; bit < 64; ++bit) {
    std::uint64_t output = 0;
    if (enforce_flags(*current580, std::uint64_t{1} << bit, output) || output) return 22;
  }
  for (const char *other : {"580.126.09", "580.126.016", "580.126.16-extra", "580.126.17"})
    if (driver_adapter("580.126.16", other) ||
        module_flavor(*current580, std::string("NVRM version: NVIDIA UNIX x86_64 Kernel Module  ") + other + " Build")) return 23;
  return 0;
}
'''


class DriverAdapter(unittest.TestCase):
    def test_observed_proprietary_driver_keeps_access_flag_and_exact_matching(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "adapter.cpp"
            source.write_text(SOURCE)
            for runtime in ("environment/workspace/runtime", "tests/runtime"):
                with self.subTest(runtime=runtime):
                    subprocess.run(["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror",
                                    "-I", str(TASK / runtime / "uvm_guard"), str(source),
                                    "-o", str(root / "adapter")],
                                   check=True, capture_output=True, timeout=60)
                    subprocess.run([str(root / "adapter")], check=True, timeout=10)
