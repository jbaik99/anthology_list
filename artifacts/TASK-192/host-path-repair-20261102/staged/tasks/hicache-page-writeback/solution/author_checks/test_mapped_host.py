"""CPU lifecycle tests of the real allocator, with CUDA ownership substituted."""
from pathlib import Path
import subprocess
import tempfile
import unittest

RUNTIME = Path(__file__).resolve().parents[2] / "environment/workspace/runtime"


class MappedHost(unittest.TestCase):
    def test_cuda_owned_mapping_guards_and_error_cleanup(self):
        cuda = '''#pragma once
#include <cstddef>
#include <cstdint>
using CUdeviceptr = uintptr_t;
using CUresult = int;
constexpr int CUDA_SUCCESS=0, CU_MEMHOSTALLOC_DEVICEMAP=2;
int cuMemHostAlloc(void**, size_t, unsigned);
int cuMemFreeHost(void*);
int cuMemHostGetFlags(unsigned*, void*);
int cuMemHostGetDevicePointer(CUdeviceptr*, void*, unsigned);
int cuGetErrorName(int, const char**);
'''
        source = r'''
#include "mapped_host.h"
#include <cassert>
#include <cerrno>
#include <sys/mman.h>
int failure=0, allocations=0, frees=0;
void* last=nullptr;
size_t last_bytes=0;
int cuMemHostAlloc(void** out, size_t bytes, unsigned flags) {
  assert(flags==CU_MEMHOSTALLOC_DEVICEMAP);
  if(failure==1) return 1;
  *out=mmap(nullptr,bytes,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
  assert(*out!=MAP_FAILED); last=*out; last_bytes=bytes; ++allocations; return 0;
}
int cuMemFreeHost(void* p) {
  assert(p==last); assert(munmap(p,last_bytes)==0); ++frees; return 0;
}
int cuMemHostGetFlags(unsigned* out, void* p) {
  assert(p==last); *out=CU_MEMHOSTALLOC_DEVICEMAP | (failure==4 ? 4 : 0);
  return failure==2 ? 1 : 0;
}
int cuMemHostGetDevicePointer(CUdeviceptr* out, void* p, unsigned) {
  *out=reinterpret_cast<CUdeviceptr>(p)+0x100000; return failure==3 ? 1 : 0;
}
int cuGetErrorName(int, const char** out) { *out="test CUDA failure"; return 0; }
void unmapped() { unsigned char state=0; errno=0;
  assert(mincore(last,4096,&state)==-1 && errno==ENOMEM); }
int main() {
  { HostBuffer b(8192); assert(b.device==reinterpret_cast<CUdeviceptr>(b.data)+0x100000);
    assert(b.allocation_flags==CU_MEMHOSTALLOC_DEVICEMAP);
    for(size_t i=0;i<b.size;++i) assert(b.data[i]==0x5a);
    assert(b.guards()); b.data[-1]=0; assert(!b.guards()); b.reset_guards();
    assert(b.guards()); b.data[b.size]=0; assert(!b.guards()); }
  assert(allocations==1 && frees==1); unmapped();
  for(failure=1;failure<=4;++failure) {
    bool raised=false; try { HostBuffer b(8192); } catch(const std::runtime_error&) { raised=true; }
    assert(raised); unmapped();
  }
  assert(allocations==4 && frees==4);
}
'''
        with tempfile.TemporaryDirectory(prefix="hicache-mapped-test-") as tmp:
            root = Path(tmp)
            (root / "cuda.h").write_text(cuda)
            (root / "test.cpp").write_text(source)
            subprocess.run(["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror",
                            "-I", str(root), "-I", str(RUNTIME), str(root / "test.cpp"),
                            "-o", str(root / "test")], check=True, timeout=60)
            subprocess.run([str(root / "test")], check=True, timeout=10)
