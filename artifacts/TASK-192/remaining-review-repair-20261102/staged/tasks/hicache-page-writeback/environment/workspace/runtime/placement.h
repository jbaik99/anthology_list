// Best-effort GPU-local CPU/memory policy, with explicit observed receipts.
#pragma once
#include <algorithm>
#include <cerrno>
#include <cctype>
#include <fstream>
#include <iomanip>
#include <linux/mempolicy.h>
#include <sched.h>
#include <sstream>
#include <string>
#include <sys/syscall.h>
#include <unistd.h>
#include <vector>

namespace placement {
inline std::string read(const std::string& path) {
  std::ifstream file(path);
  std::string result;
  std::getline(file, result);
  return result;
}
inline std::vector<int> cpu_list(std::string text) {
  std::vector<int> result;
  std::istringstream stream(text);
  std::string part;
  try {
    while (std::getline(stream, part, ',')) {
      auto dash = part.find('-');
      int first = std::stoi(part);
      int last = dash == std::string::npos ? first : std::stoi(part.substr(dash + 1));
      if (first < 0 || last < first || last >= CPU_SETSIZE) return {};
      for (int cpu = first; cpu <= last; ++cpu) result.push_back(cpu);
    }
  } catch (...) { return {}; }
  return result;
}
inline std::string affinity() {
  cpu_set_t mask;
  CPU_ZERO(&mask);
  if (sched_getaffinity(0, sizeof(mask), &mask)) return "unavailable";
  std::ostringstream out;
  bool first = true;
  for (int i = 0; i < CPU_SETSIZE; ++i) if (CPU_ISSET(i, &mask)) {
    if (!first) out << ',';
    first = false;
    out << i;
  }
  return out.str();
}
struct Policy {
  std::string pci, link_speed, link_width, max_link_speed, max_link_width, before, after;
  std::string link_observation;
  int node = -1, affinity_errno = 0, memory_errno = 0;
  bool cpu_bound = false, memory_bound = false;
  explicit Policy(std::string address) : pci(std::move(address)), before(affinity()) {
    std::transform(pci.begin(), pci.end(), pci.begin(), [](unsigned char c) { return std::tolower(c); });
    const std::string root = "/sys/bus/pci/devices/" + pci + "/";
    refresh_link("before_context");
    try { node = std::stoi(read(root + "numa_node")); } catch (...) {}
    if (node >= 0 && node < 4096) {
      cpu_set_t allowed, selected;
      CPU_ZERO(&allowed); CPU_ZERO(&selected);
      if (sched_getaffinity(0, sizeof(allowed), &allowed) == 0) {
        for (int cpu : cpu_list(read("/sys/devices/system/node/node" + std::to_string(node) + "/cpulist")))
          if (CPU_ISSET(cpu, &allowed)) CPU_SET(cpu, &selected);
        if (CPU_COUNT(&selected)) {
          cpu_bound = sched_setaffinity(0, sizeof(selected), &selected) == 0;
          if (!cpu_bound) affinity_errno = errno;
        } else affinity_errno = EINVAL;
      } else affinity_errno = errno;
      constexpr size_t bits = sizeof(unsigned long) * 8;
      std::vector<unsigned long> mask(size_t(node) / bits + 1, 0);
      mask[size_t(node) / bits] |= 1UL << (size_t(node) % bits);
      memory_bound = syscall(SYS_set_mempolicy, MPOL_BIND, mask.data(), node + 1) == 0;
      if (!memory_bound) memory_errno = errno;
    }
    after = affinity();
  }
  template<class Read = decltype(&read)>
  void refresh_link(const std::string& observation, Read read_link = &read) {
    const std::string root = "/sys/bus/pci/devices/" + pci + "/";
    link_speed = read_link(root + "current_link_speed");
    link_width = read_link(root + "current_link_width");
    max_link_speed = read_link(root + "max_link_speed");
    max_link_width = read_link(root + "max_link_width");
    link_observation = observation;
  }
  std::string json() const {
    std::ostringstream out;
    out << "{\"pci\":" << std::quoted(pci) << ",\"gpu_numa_node\":" << node
        << ",\"pcie_link_speed\":" << std::quoted(link_speed)
        << ",\"pcie_link_width\":" << std::quoted(link_width)
        << ",\"pcie_max_link_speed\":" << std::quoted(max_link_speed)
        << ",\"pcie_max_link_width\":" << std::quoted(max_link_width)
        << ",\"pcie_link_observation\":" << std::quoted(link_observation)
        << ",\"cpu_affinity_before\":" << std::quoted(before)
        << ",\"cpu_affinity_after\":" << std::quoted(after)
        << ",\"cpu_bound\":" << (cpu_bound ? "true" : "false")
        << ",\"cpu_bind_errno\":" << affinity_errno
        << ",\"memory_bound\":" << (memory_bound ? "true" : "false")
        << ",\"memory_bind_errno\":" << memory_errno << '}';
    return out.str();
  }
};
inline std::string sample_nodes(void* data, size_t bytes) {
  std::ostringstream out;
  out << '[';
  for (size_t i = 0; i < 16; ++i) {
    auto* page = static_cast<unsigned char*>(data) + ((bytes / 4096 - 1) * i / 15) * 4096;
    int node = -1;
    int error = syscall(SYS_get_mempolicy, &node, nullptr, 0, page, MPOL_F_NODE | MPOL_F_ADDR) == 0 ? 0 : errno;
    if (i) out << ',';
    out << "{\"offset\":" << (page - static_cast<unsigned char*>(data))
        << ",\"node\":" << node << ",\"errno\":" << error << '}';
  }
  return out.str() + ']';
}
}  // namespace placement
