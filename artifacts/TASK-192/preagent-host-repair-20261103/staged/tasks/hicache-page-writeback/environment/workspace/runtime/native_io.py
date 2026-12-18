"""Bounded native pipe I/O; authoritative elapsed time stays in evaluate.py."""
import ctypes
import errno
import math
import os


class NativeRoundtrip:
    def __init__(self, library="/opt/hicache/native_io.so"):
        self.library = ctypes.CDLL(str(library))
        self.call = self.library.hicache_roundtrip
        self.call.argtypes = (ctypes.c_int, ctypes.c_int, ctypes.c_void_p,
                              ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t,
                              ctypes.c_int64)
        self.call.restype = ctypes.c_int

    def exchange(self, input_fd, output_fd, command, response_size, deadline):
        if (type(command) is not bytes or not 0 < len(command) <= 1024
                or type(response_size) is not int or not 0 < response_size <= 1024
                or not math.isfinite(deadline) or not 0 < deadline < 9e9):
            raise ValueError("Invalid bounded CPU transport request")
        response = ctypes.create_string_buffer(response_size)
        error = self.call(input_fd, output_fd, command, len(command), response,
                          response_size, int(deadline * 1e9))
        if error == errno.ETIMEDOUT:
            raise TimeoutError(error, "Native CPU transport deadline exceeded")
        if error:
            raise OSError(error, os.strerror(error))
        return response.raw
