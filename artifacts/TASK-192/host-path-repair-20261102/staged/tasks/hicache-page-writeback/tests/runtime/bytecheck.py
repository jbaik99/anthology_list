"""Exact CPU byte comparison without an array-sized boolean temporary."""
import ctypes

_memcmp = ctypes.CDLL(None).memcmp
_memcmp.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t)
_memcmp.restype = ctypes.c_int


def equal(actual, expected):
    # Both arrays are constructed by the trusted supervisor. Check shape and
    # layout before passing their bounded, live allocations to libc.
    if (actual.shape != expected.shape or actual.dtype != expected.dtype
            or not actual.flags.c_contiguous or not expected.flags.c_contiguous
            or actual.dtype.hasobject):
        raise ValueError("Byte comparison requires matching contiguous numeric arrays")
    return _memcmp(actual.ctypes.data, expected.ctypes.data, actual.nbytes) == 0
