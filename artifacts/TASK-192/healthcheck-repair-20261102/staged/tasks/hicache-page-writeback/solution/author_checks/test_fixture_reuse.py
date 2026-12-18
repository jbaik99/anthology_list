"""Reused CPU storage must preserve fresh poison, exact oracles and transport."""
from pathlib import Path
import sys
import unittest

import numpy as np

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "environment/workspace/runtime"))
from fixtures import make_fixture, mapping_bucket, PAGE
from transport import BulkTransport
from cpu_bulk import BulkCPU


class FixtureReuse(unittest.TestCase):
    def test_repeated_maps_poison_and_full_oracle_agree_with_independent_copy(self):
        storage = {}
        sources = None
        previous = None
        for i, mode in enumerate(("contiguous", "permuted", "scattered", "boundary") * 3):
            fixture = make_fixture(2, 8, 3, mode, 731 + i, i % 2, storage=storage)
            if sources is None:
                sources = tuple(array.copy() for array in fixture.sources)
            self.assertEqual(mapping_bucket(fixture.src_pages, fixture.dst_pages), i % 2)
            for kv in range(2):
                np.testing.assert_array_equal(fixture.sources[kv], sources[kv])
                expected = fixture.initial[kv].copy()
                for src, dst in zip(fixture.src_pages, fixture.dst_pages):
                    s, d = int(src) * PAGE, int(dst) * PAGE
                    answer = sources[kv][:, s:s+PAGE, :].transpose(1, 0, 2)
                    self.assertTrue(np.all(fixture.initial[kv][d:d+PAGE] != answer))
                    expected[d:d+PAGE] = answer
                np.testing.assert_array_equal(fixture.expected[kv], expected)
                for array in (fixture.sources[kv], fixture.initial[kv], fixture.expected[kv]):
                    self.assertFalse(array.flags.writeable)
            if previous is not None:
                self.assertIs(previous.sources[0], fixture.sources[0])
                self.assertIs(previous.initial[0], fixture.initial[0])
            previous = fixture

    def test_incremental_input_bytes_are_exact_and_repeated_stage_forces_refresh(self):
        storage = {}
        first = make_fixture(2, 8, 3, "scattered", 812, 0, storage=storage)
        transport = BulkTransport(first.sources[0].nbytes)
        self.addCleanup(transport.close)
        for i in range(8):
            fixture = first if i == 0 else make_fixture(2, 8, 3, "scattered", 813+i, 0, storage=storage)
            transport.load(fixture)
            expected = b"".join(array.tobytes() for array in (*fixture.sources, *fixture.initial))
            self.assertEqual(transport.input[:], expected)
        # Staging a current fixture twice must repair even unchanged regions.
        transport.input[0:2] = b"xx"
        transport.load(fixture)
        self.assertEqual(transport.input[:], expected)
        with self.assertRaisesRegex(ValueError, "next pair"):
            transport.load(first)

    def test_replay_of_the_recorded_seed_sequence_is_identical(self):
        left, right = {}, {}
        for seed in (912, 1231, 1789):
            a = make_fixture(2, 8, 3, "scattered", seed, 1, storage=left)
            b = make_fixture(2, 8, 3, "scattered", seed, 1, storage=right)
            for x, y in zip((*a.sources, *a.initial, *a.expected, a.src_pages, a.dst_pages),
                            (*b.sources, *b.initial, *b.expected, b.src_pages, b.dst_pages)):
                np.testing.assert_array_equal(x, y)

    def test_bulk_transport_refreshes_only_changed_pages_without_losing_bytes(self):
        from unittest import mock
        storage = {}
        fixture = make_fixture(2, 8, 3, "scattered", 4091, 0, storage=storage)
        transport = BulkTransport(fixture.sources[0].nbytes)
        self.addCleanup(transport.close)
        pool = BulkCPU([])
        self.addCleanup(pool.close)
        transport.bulk = pool
        with mock.patch.object(pool, "copy_ranges", wraps=pool.copy_ranges) as copies:
            transport.load(fixture)
            self.assertEqual(sum(n for _, _, n in copies.call_args.args[0]), 4*transport.pool_bytes)
            fixture = make_fixture(2, 8, 3, "scattered", 4092, 0, storage=storage)
            transport.load(fixture)
            self.assertEqual(sum(n for _, _, n in copies.call_args.args[0]), 2*3*64*2*8*2)
            self.assertEqual(transport.input[:], b"".join(a.tobytes() for a in (*fixture.sources,*fixture.initial)))
            pool.assert_idle()
