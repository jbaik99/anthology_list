"""Unregistered CPU bulk transport; control messages still use bounded pipes."""
import contextlib
import ctypes
import fcntl
import mmap
import os


class BulkTransport:
    def __init__(self, pool_bytes):
        self.pool_bytes = pool_bytes
        self.size = 4 * pool_bytes
        self.resources = contextlib.ExitStack()
        self.fixture_storage = None
        self.fixture_revision = None
        try:
            self.input_fd, self.input = self._buffer("hicache-input", mmap.ACCESS_WRITE)
            self.snapshot_fd, self.snapshot = self._buffer("hicache-snapshot", mmap.ACCESS_READ)
            self.worker_input_fd = os.open(f"/proc/self/fd/{self.input_fd}", os.O_RDONLY)
            self.resources.callback(os.close, self.worker_input_fd)
        except BaseException:
            self.close()
            raise

    def _buffer(self, name, access):
        fd = os.memfd_create(name, os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
        self.resources.callback(os.close, fd)
        os.ftruncate(fd, self.size)
        fcntl.fcntl(fd, fcntl.F_ADD_SEALS,
                    fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL)
        mapping = mmap.mmap(fd, self.size, access=access)
        self.resources.callback(mapping.close)
        return fd, mapping

    def load(self, fixture):
        offset = 0
        bulk = getattr(self, 'bulk', None)
        operations = []
        destination = (ctypes.addressof(ctypes.c_char.from_buffer(self.input))
                       if bulk is not None else None)
        storage = getattr(fixture, "storage", None)
        revision = getattr(fixture, "revision", None)
        if isinstance(storage, dict) and revision != storage.get("revision"):
            raise ValueError("A fixture cannot be reused after the next pair is prepared")
        incremental = (isinstance(storage, dict) and self.fixture_storage is storage and
                       self.fixture_revision is not None and revision == self.fixture_revision + 1)
        # Invalidate first: any partial/failed copy forces a complete refresh.
        self.fixture_storage = self.fixture_revision = None
        for index, array in enumerate((*fixture.sources, *fixture.initial)):
            data = memoryview(array).cast("B")
            if len(data) != self.pool_bytes:
                raise ValueError("Fixture does not match transport geometry")
            ranges = [(0, len(data))]
            if incremental:
                page_bytes = array.shape[1] * array.shape[2] * array.itemsize * 64
                ranges = [] if index < 2 else [(int(page) * page_bytes, page_bytes)
                                               for page in fixture.dst_pages]
            for start, size in ranges:
                if bulk is None:
                    self.input[offset + start:offset + start + size] = data[start:start + size]
                else:
                    operations.append((destination + offset + start, array.ctypes.data + start, size))
            offset += len(data)
        if bulk is not None:
            bulk.copy_ranges(operations)
        if isinstance(storage, dict):
            self.fixture_storage, self.fixture_revision = storage, revision

    def close(self):
        self.resources.close()
