"""CPU-only indexed-copy oracle. No CUDA imports or worker-owned references."""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
import hashlib
import numpy as np

TOKENS = 8192
PAGE = 64
# Approved proposal, section 04: all eight geometries and all three mapping
# classes contribute equally to performance. Large cases are not advisory.
GEOMETRIES = ((16, 256, 4), (16, 1024, 4), (32, 256, 8),
              (32, 1024, 16), (64, 512, 16), (16, 2048, 64),
              (64, 1024, 32), (64, 1024, 64))
REGRESSION_GEOMETRIES = ()


@dataclass
class Fixture:
    sources: tuple
    initial: tuple
    src_pages: np.ndarray
    dst_pages: np.ndarray
    storage: dict | None = None
    revision: int = 0

    @cached_property
    def expected(self):
        # Supervisor-private, contiguous references. Construct once per fixture,
        # not once per timed call; never send these answer buffers to the worker.
        result = tuple(array.copy() for array in self.initial)
        for kv in range(2):
            for src_page, dst_page in zip(self.src_pages, self.dst_pages):
                s, d = int(src_page) * PAGE, int(dst_page) * PAGE
                result[kv][d:d + PAGE] = self.sources[kv][:, s:s + PAGE, :].transpose(1, 0, 2)
            result[kv].flags.writeable = False
        return result

    def expected_page(self, kv, dst_page):
        where = np.flatnonzero(self.dst_pages == dst_page)
        if not len(where):
            return self.initial[kv][dst_page * PAGE:(dst_page + 1) * PAGE]
        src_page = int(self.src_pages[int(where[0])])
        return self.sources[kv][:, src_page * PAGE:(src_page + 1) * PAGE, :].transpose(1, 0, 2)


def mapping_bucket(src, dst):
    return hashlib.sha256(src.astype("<u4").tobytes() + dst.astype("<u4").tobytes()).digest()[0] & 1


def draw_mapping(rng, count, kind):
    if not count:
        return np.empty(0, dtype="<u4"), np.empty(0, dtype="<u4")
    if kind == "boundary":
        if count == 1:
            src = np.array([rng.integers(128)], dtype="<u4")
            dst = np.array([rng.choice([0, 127])], dtype="<u4")
        else:
            src = rng.permutation(np.array([127, 0, 126], dtype="<u4"))[:count]
            dst = rng.permutation(np.array([0, 127, 126], dtype="<u4"))[:count]
        return src, dst
    if kind in ("contiguous", "permuted"):
        first = int(rng.integers(0, 129 - count))
        dst = np.arange(first, first + count, dtype="<u4")
        src_first = int(rng.integers(0, 129 - count))
        src = np.arange(src_first, src_first + count, dtype="<u4")
        if kind == "permuted" and count > 1:
            # Both selected sets remain contiguous, but request order and
            # source/destination association are independently permuted.
            src = src[rng.permutation(count)]
            dst = dst[rng.permutation(count)]
        return src, dst
    if kind != "scattered":
        raise ValueError(f"Unknown mapping: {kind}")
    first = int(rng.integers(128))
    remainder = np.delete(np.arange(128, dtype="<u4"), first)
    dst = np.concatenate((np.array([first], dtype="<u4"), rng.choice(remainder, count - 1, replace=False)))
    src = rng.choice(128, count, replace=False).astype("<u4")
    return src, dst.astype("<u4")


def page_mapping(rng, count, kind, bucket):
    # Draw reproducible mappings while preserving shape and mapping classes.
    for _ in range(4096):
        src, dst = draw_mapping(rng, count, kind)
        if not count or mapping_bucket(src, dst) == bucket:
            return src, dst
    raise RuntimeError("Unable to draw a mapping in the requested domain")


def make_fixture(layers, width, pages, kind, seed, bucket, storage=None):
    if storage is not None:
        return reused_fixture(layers, width, pages, kind, seed, bucket, storage)
    rng = np.random.default_rng(seed)
    src_pages, dst_pages = page_mapping(rng, pages, kind, bucket)
    sources = tuple(rng.integers(0, 65536, (layers, TOKENS, width), dtype=np.uint16)
                    for _ in range(2))
    initial = tuple(rng.integers(0, 65536, (TOKENS, layers, width), dtype=np.uint16)
                    for _ in range(2))
    # Include bit-level edge patterns deliberately, not floating point samples.
    edges = np.array([0x0000, 0x8000, 0x7f80, 0xff80, 0x7fc1, 0x0001, 0xffff], dtype=np.uint16)
    for kv in range(2):
        for src_page, dst_page in zip(src_pages, dst_pages):
            s, d = int(src_page) * PAGE, int(dst_page) * PAGE
            sources[kv][0, s, :len(edges)] = edges
            expected = sources[kv][:, s:s + PAGE, :].transpose(1, 0, 2)
            # Retain independent random poison. Reject coincident words rather
            # than encoding the answer through an invertible transformation.
            # Every selected word still differs, including the word inspected
            # by the retained "already copied" negative control.
            poison = initial[kv][d:d + PAGE]
            matches = poison == expected
            while np.any(matches):
                poison[matches] = rng.integers(0, 65536, int(np.count_nonzero(matches)),
                                               dtype=np.uint16)
                matches = poison == expected
    return Fixture(sources, initial, src_pages, dst_pages)


def reused_fixture(layers, width, pages, kind, seed, bucket, storage):
    """One sequential case owns immutable sources and reusable CPU buffers.

    Only selected poison pages change between pairs. Both calls still reset
    every working source/destination byte, and every call is fully compared.
    The private oracle is updated only between pairs, never during execution.
    """
    rng = np.random.default_rng(seed)
    src_pages, dst_pages = page_mapping(rng, pages, kind, bucket)
    if not storage:
        sources = tuple(rng.integers(0, 65536, (layers, TOKENS, width), dtype=np.uint16)
                        for _ in range(2))
        edges = np.array([0, 0x8000, 0x7f80, 0xff80, 0x7fc1, 1, 0xffff], dtype=np.uint16)
        for array in sources:
            array[0, ::PAGE, :len(edges)] = edges
            array.flags.writeable = False
        storage.update(geometry=(layers, width), seed=seed, sources=sources,
                       initial=tuple(rng.integers(0, 65536, (TOKENS, layers, width), dtype=np.uint16)
                                     for _ in range(2)), previous_pages=(), revision=0)
    if storage["geometry"] != (layers, width):
        raise ValueError("A fixture storage belongs to one geometry")
    sources, initial = storage["sources"], storage["initial"]
    for kv in range(2):
        initial[kv].flags.writeable = True
        for src_page, dst_page in zip(src_pages, dst_pages):
            s, d = int(src_page) * PAGE, int(dst_page) * PAGE
            poison = initial[kv][d:d + PAGE]
            poison[:] = rng.integers(0, 65536, poison.shape, dtype=np.uint16)
            expected = sources[kv][:, s:s + PAGE, :].transpose(1, 0, 2)
            matches = poison == expected
            while np.any(matches):
                poison[matches] = rng.integers(0, 65536, int(np.count_nonzero(matches)), dtype=np.uint16)
                matches = poison == expected
        initial[kv].flags.writeable = False
    if "expected" not in storage:
        storage["expected"] = tuple(array.copy() for array in initial)
    for kv, expected in enumerate(storage["expected"]):
        expected.flags.writeable = True
        # Restore pages selected by the previous pair, including ones that
        # become unselected. Then independently gather this pair's answer.
        for page in storage["previous_pages"]:
            start = int(page) * PAGE
            expected[start:start + PAGE] = initial[kv][start:start + PAGE]
        for src_page, dst_page in zip(src_pages, dst_pages):
            s, d = int(src_page) * PAGE, int(dst_page) * PAGE
            expected[d:d + PAGE] = sources[kv][:, s:s + PAGE, :].transpose(1, 0, 2)
        expected.flags.writeable = False
    storage["previous_pages"] = tuple(map(int, dst_pages))
    storage["revision"] += 1
    fixture = Fixture(sources, initial, src_pages, dst_pages, storage, storage["revision"])
    fixture.__dict__["expected"] = storage["expected"]
    return fixture


def cases(quick=False):
    # Correctness-only probes exercise zero, boundary, and partial chunks.
    edges = [(16, 256, 0, "contiguous", False),
             (16, 256, 1, "boundary", False),
             (16, 256, 3, "boundary", False),
             ((32 if quick else 64), 1024, 5, "scattered", False)]
    geometries = (GEOMETRIES[0], GEOMETRIES[1], GEOMETRIES[3], GEOMETRIES[-1]) if quick else GEOMETRIES
    modes = ("scattered",) if quick else ("contiguous", "permuted", "scattered")
    return edges + [(l, d, p, mode, True) for l, d, p in geometries for mode in modes]


def regression_cases():
    """No extra advisory suite: every proposal case is in the primary metric."""
    return [(l, d, p, mode, True) for l, d, p in REGRESSION_GEOMETRIES
            for mode in ("contiguous", "permuted", "scattered")]
