"""CPU lifecycle tests of the real allocator, with CUDA registration substituted."""
from pathlib import Path
import subprocess
import tempfile
import unittest

RUNTIME = Path(__file__).resolve().parents[2] / "environment/workspace/runtime"


class MappedHost(unittest.TestCase):
    def test_first_touch_precedes_registration_and_errors_release_resources(self):
        cuda = '''#pragma once
#include <cstddef>
#include <cstdint>
using CUdeviceptr = uintptr_t;
using CUresult = int;
constexpr int CUDA_SUCCESS=0, CU_MEMHOSTREGISTER_DEVICEMAP=2;
int cuMemHostRegister(void*, size_t, unsigned);
int cuMemHostUnregister(void*);
int cuMemHostGetDevicePointer(CUdeviceptr*, void*, unsigned);
int cuGetErrorName(int, const char**);
'''
        source = r'''
#include "mapped_host.h"
#include <cassert>
#include <cerrno>
int failure=0, registrations=0, unregistrations=0;
void* last=nullptr;
int cuMemHostRegister(void* p, size_t bytes, unsigned flags) {
  last=p; assert(flags==CU_MEMHOSTREGISTER_DEVICEMAP);
  const auto* data=static_cast<const unsigned char*>(p);
  for(size_t i=0;i<bytes;++i) assert(data[i]==0x5a);
  ++registrations; return failure==1 ? 1 : 0;
}
int cuMemHostUnregister(void* p) { assert(p==last); ++unregistrations; return 0; }
int cuMemHostGetDevicePointer(CUdeviceptr* out, void* p, unsigned) {
  *out=reinterpret_cast<CUdeviceptr>(p); return failure==2 ? 1 : 0;
}
int cuGetErrorName(int, const char** out) { *out="test CUDA failure"; return 0; }
void unmapped() { unsigned char state=0; errno=0;
  assert(mincore(last,4096,&state)==-1 && errno==ENOMEM); }
int main() {
  { HostBuffer b(8192); assert(b.device==reinterpret_cast<CUdeviceptr>(b.data));
    assert(b.guards()); b.data[-1]=0; assert(!b.guards()); b.reset_guards();
    assert(b.guards()); b.data[b.size]=0; assert(!b.guards()); }
  assert(registrations==1 && unregistrations==1); unmapped();
  for(failure=1;failure<=2;++failure) {
    bool raised=false; try { HostBuffer b(8192); } catch(const std::runtime_error&) { raised=true; }
    assert(raised); unmapped();
  }
  assert(registrations==3 && unregistrations==2);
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
