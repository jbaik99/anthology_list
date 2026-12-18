"""Exact cached oracle: full storage coverage, including untouched bytes."""
import sys
from pathlib import Path
import unittest
import numpy as np

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "environment/workspace/runtime"))
from fixtures import make_fixture, PAGE
from bytecheck import equal


class ByteCheck(unittest.TestCase):
    def test_cached_answers_match_independent_page_oracle(self):
        for pages, kind in ((0, "contiguous"), (1, "boundary"), (3, "boundary"), (9, "scattered")):
            fixture = make_fixture(2, 8, pages, kind, 871, 0)
            expected = fixture.expected
            self.assertIs(expected, fixture.expected)
            for kv in range(2):
                self.assertFalse(expected[kv].flags.writeable)
                self.assertFalse(np.shares_memory(expected[kv], fixture.initial[kv]))
                self.assertFalse(np.shares_memory(expected[kv], fixture.sources[kv]))
                for page in range(128):
                    self.assertTrue(np.array_equal(expected[kv][page * PAGE:(page + 1) * PAGE],
                                                   fixture.expected_page(kv, page)))

    def test_first_middle_last_byte_faults_in_source_and_destination(self):
        fixture = make_fixture(2, 8, 3, "boundary", 872, 0)
        for expected in (*fixture.expected, *fixture.sources):
            actual = expected.copy()
            self.assertTrue(equal(actual, expected))
            raw = actual.view(np.uint8).reshape(-1)
            for offset in (0, 1, raw.size // 2, raw.size - 2, raw.size - 1):
                raw[offset] ^= 1
                self.assertFalse(equal(actual, expected), offset)
                raw[offset] ^= 1

    def test_invalid_layout_never_reaches_memcmp(self):
        a = np.arange(32, dtype=np.uint16).reshape(4, 8)
        for b in (a.T, a[:, ::2], a.astype(np.uint32)):
            with self.assertRaises(ValueError):
                equal(a, b)
        with self.assertRaises(ValueError):
            equal(a.T, a.T)
        objects = np.array([object()], dtype=object)
        with self.assertRaises(ValueError):
            equal(objects, objects)
