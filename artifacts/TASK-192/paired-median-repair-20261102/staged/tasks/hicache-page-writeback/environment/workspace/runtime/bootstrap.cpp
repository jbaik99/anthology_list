// The worker's CUDA dependency is loaded only after process-local UVM isolation.
#include "uvm_guard/guard.h"
#include <cstdio>
#include <dlfcn.h>
#include <fcntl.h>
#include <initializer_list>
#include <sys/stat.h>
#include <unistd.h>

int main(int argc, char** argv) {
  if (geteuid() == 0) {
    std::fputs("Worker must run as the submission account\n", stderr);
    return 3;
  }
  if (hicache_uvm_guard_start() != 0) {
    std::fprintf(stderr, "ENV_UNSUPPORTED: %s\n", hicache_uvm_guard_status_json());
    return 78;
  }
  // A fixed image-owned path; no candidate-supplied host library or entry point.
  constexpr auto path = "/opt/hicache/worker.so";
  struct stat info{};
  for (const char* directory : {"/", "/opt", "/opt/hicache"}) {
    if (lstat(directory, &info) || !S_ISDIR(info.st_mode) || info.st_uid != 0 ||
        (info.st_mode & 0022)) {
      std::fputs("Trusted worker directory is writable or indirect\n", stderr);
      return 3;
    }
  }
  int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
  if (fd < 0 || fstat(fd, &info) || !S_ISREG(info.st_mode) || info.st_uid != 0 ||
      (info.st_mode & 0022)) {
    std::fputs("Trusted worker library is missing or writable\n", stderr);
    if (fd >= 0) close(fd);
    return 3;
  }
  // /opt/hicache and ancestors are image-owned, without submission write access.
  void* library = dlopen(path, RTLD_NOW | RTLD_LOCAL);
  close(fd);
  if (!library) {
    std::fprintf(stderr, "Cannot load trusted CUDA worker: %s\n", dlerror());
    return 3;
  }
  using Entry = int (*)(int, char**);
  auto entry = reinterpret_cast<Entry>(dlsym(library, "hicache_worker_main"));
  if (!entry) {
    std::fputs("Trusted worker entry point is missing\n", stderr);
    return 3;
  }
  // Keep the library and the IP-bound syscall filter alive until process exit.
  return entry(argc, argv);
}
