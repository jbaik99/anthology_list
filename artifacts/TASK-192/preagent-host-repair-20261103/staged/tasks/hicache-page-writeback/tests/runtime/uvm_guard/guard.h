// Adapted from Kartik's process-local UVM guard; attribution in PROVENANCE.md.
// Original Git blob: 63d36e72aacfc1b3f369952d8469fa96830e364c. See PROVENANCE.md.
#pragma once

#include <cstddef>
#include <cstdint>
#include "driver_adapter.h"

// The bootstrap calls start before loading Python or CUDA. The executor calls
// verify after creating its first current context and before candidate admission.
// Failures return -1 and permanently invalidate the guard. Unexpected UVM
// initializer failures after start terminate the process with exit status 78.
extern "C" int hicache_uvm_guard_start() noexcept;
extern "C" int hicache_uvm_guard_verify() noexcept;
// Thread-local JSON snapshot; valid until this thread's next status call.
extern "C" const char *hicache_uvm_guard_status_json() noexcept;

namespace hicache_uvm_guard_detail {
// Layouts are identical in the audited drivers listed in driver_adapter.h.
// This is an internal kernel ABI, not a CUDA toolkit version-dependent type.
constexpr unsigned long initialize_command = 0x30000001UL;
constexpr unsigned long pageable_command = 39UL;
struct alignas(8) Initialize {
  std::uint64_t flags;
  std::uint32_t rm_status;
};
struct Pageable {
  std::uint8_t pageable;
  std::uint8_t padding[3];
  std::uint32_t rm_status;
};
static_assert(sizeof(std::uint32_t) == 4);
static_assert(sizeof(Initialize) == 16 && alignof(Initialize) == 8);
static_assert(offsetof(Initialize, flags) == 0);
static_assert(offsetof(Initialize, rm_status) == 8);
static_assert(sizeof(Pageable) == 8 && offsetof(Pageable, rm_status) == 4);

// Shared implementation primitives used by the separate CPU boundary test.
// Neither sets the production guard's started/verified state.
__attribute__((visibility("hidden"))) int install_filter() noexcept;
extern "C" __attribute__((visibility("hidden")))
long hicache_uvm_initializer_syscall(int, unsigned long, void *) noexcept;
} // namespace hicache_uvm_guard_detail
