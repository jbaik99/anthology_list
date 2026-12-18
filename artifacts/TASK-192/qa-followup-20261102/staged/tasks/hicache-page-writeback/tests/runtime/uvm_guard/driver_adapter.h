// Adapted from Kartik's process-local UVM guard; attribution in PROVENANCE.md.
// Original Git blob: eb3dd0fea10ebe11a07300918bbb5a58fbb54598. See PROVENANCE.md.
#pragma once

#include <cstdint>
#include <cstring>
#include <string_view>

namespace hicache_uvm_guard_detail {
struct DriverAdapter {
  const char *version;
  const char *source_commit;
  std::uint64_t disable_access;
  std::uint64_t initialization_mask;
  const char *proprietary_package_sha256 = nullptr;
};

// Internal UVM ABI: 610's old HMM bit disables migration, not access.
inline const DriverAdapter *driver_adapter(const char *nvidia, const char *uvm) {
  static constexpr DriverAdapter audited[] = {
      {"580.105.08", "2af9f1f0f7de4988432d4ae875b5858ffdb09cc2", 1, 3},
      {"580.126.09", "455d4b8b75f56d7483489c255705d064fdedf3c6", 1, 3,
       "4cac53e48f8adff661d47c8788ed24059a248c9fd8098ceafd088a498986ec26"},
      {"580.126.16", "ea77b4f9169d7fc4ab26b03b143d57d9c6f213ea", 1, 3,
       "488cee29d044db7363ef0e2fe16ad360351e9ccc0a050dbdd1b588e380165bc8"},
      {"580.159.03", "4dbb564094c7a73fe222b9b010d7782638643c65", 1, 3,
       "91a8b1dab05282c9ca6458a362a31587f6902add5198a1ce006c4695b0c75a69"},
      {"580.173.02", "6a96469ad3c952050f7e20e62e4d48f194e1f89d", 1, 3,
       "8d8eb9001e05a9a8a663d3d5d304feb64ef2844ee185ccdfd952786820f46e1b"},
      {"580.178.04", "c8e699821c23e4335bf23330a54a23d15cfb95e9", 1, 3},
      {"595.71.05", "51edebee79919b54f498c19a0be31982cd97646e", 1, 3},
      {"595.91.07", "9f087a6d4e86d85acc0ce1d354d6276fe5047b29", 1, 3},
      {"610.43.02", "57130a2702d565be81200ea2e114abcb0455e8bb", 4, 7,
       "4d53abaa1e0e1d502b40ecf145c831c331304adb9bdcb83293a0b393fb6d00d0"},
      {"610.57.04", "e4a5faa2567f28c8eabe0ebb6422b6d0abcf37eb", 4, 7},
  };
  if (!nvidia || !uvm || std::strcmp(nvidia, uvm) != 0) return nullptr;
  for (const auto &adapter : audited)
    if (std::strcmp(nvidia, adapter.version) == 0) return &adapter;
  return nullptr;
}

// The banner identifies the source family, not the memory protection itself.
// Match its version token, never a version mentioned later in build metadata.
inline const char *module_flavor(const DriverAdapter &adapter, std::string_view banner) {
  const auto matches = [&](std::string_view prefix) {
    if (banner.substr(0, prefix.size()) != prefix) return false;
    auto version = banner.substr(prefix.size());
    const auto start = version.find_first_not_of(" \t");
    if (start == std::string_view::npos) return false;
    version.remove_prefix(start);
    const auto end = version.find_first_of(" \t");
    return end != std::string_view::npos && version.substr(0, end) == adapter.version;
  };
  if (matches("NVRM version: NVIDIA UNIX Open Kernel Module for x86_64 ")) return "open";
  if (adapter.proprietary_package_sha256 &&
      matches("NVRM version: NVIDIA UNIX x86_64 Kernel Module ")) return "proprietary";
  return nullptr;
}

inline bool enforce_flags(const DriverAdapter &adapter, std::uint64_t input,
                          std::uint64_t &output) {
  if (input & ~adapter.initialization_mask) return false;
  output = input | adapter.disable_access;
  return true;
}
} // namespace hicache_uvm_guard_detail
