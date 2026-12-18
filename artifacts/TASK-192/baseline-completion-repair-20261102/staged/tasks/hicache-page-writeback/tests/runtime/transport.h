// CPU-only bulk transport. Never register these mappings with CUDA.
#pragma once
#include <cstddef>
#include <stdexcept>
#include <sys/mman.h>
#include <sys/stat.h>

struct TransportMapping {
  unsigned char* data = nullptr;
  size_t size;
  TransportMapping(int fd, size_t bytes, bool writable) : size(bytes) {
    struct stat info {};
    if (fstat(fd, &info) || info.st_size != static_cast<off_t>(bytes))
      throw std::runtime_error("Invalid transport size");
    void* mapped = mmap(nullptr, size, PROT_READ | (writable ? PROT_WRITE : 0),
                        MAP_SHARED, fd, 0);
    if (mapped == MAP_FAILED) throw std::runtime_error("Transport mmap failed");
    data = static_cast<unsigned char*>(mapped);
  }
  TransportMapping(const TransportMapping&) = delete;
  TransportMapping& operator=(const TransportMapping&) = delete;
  ~TransportMapping() { if (data) munmap(data, size); }
};
