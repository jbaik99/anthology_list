"""CPU-only old/new exact oracle comparison; excludes GPU snapshot transport."""
import argparse
import json
from pathlib import Path
import platform
import statistics
import sys
import time
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "environment/workspace/runtime"))
from fixtures import make_fixture, PAGE
from bytecheck import equal


def benchmark(layers, width, pages, repetitions):
    fixture = make_fixture(layers, width, pages, "scattered", 193200, 0)
    start = time.perf_counter()
    expected = fixture.expected
    construction = time.perf_counter() - start
    destination = tuple(a.copy() for a in expected)
    source = tuple(a.copy() for a in fixture.sources)
    samples = {"previous": [], "cached_memcmp": []}
    for repetition in range(repetitions + 1):
        for method in (("previous", "cached_memcmp") if repetition % 2 else ("cached_memcmp", "previous")):
            start = time.perf_counter()
            if method == "previous":
                for kv in range(2):
                    for page in range(128):
                        assert np.array_equal(destination[kv][page * PAGE:(page + 1) * PAGE],
                                              fixture.expected_page(kv, page))
                    for layer in range(layers):
                        assert np.array_equal(source[kv][layer], fixture.sources[kv][layer])
            else:
                for kv in range(2):
                    assert equal(destination[kv], expected[kv])
                    assert equal(source[kv], fixture.sources[kv])
            if repetition:
                samples[method].append(time.perf_counter() - start)
    medians = {key: statistics.median(value) for key, value in samples.items()}
    return {"geometry": [layers, width, pages], "reference_build_seconds": construction,
            "extra_reference_bytes": sum(a.nbytes for a in expected),
            "samples": samples, "median_seconds": medians,
            "cpu_comparison_speedup": medians["previous"] / medians["cached_memcmp"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--layers", type=int, default=16)
    parser.add_argument("--width", type=int, default=256)
    parser.add_argument("--pages", type=int, default=4)
    parser.add_argument("--repetitions", type=int, default=5)
    args = parser.parse_args()
    print(json.dumps({"host": platform.uname()._asdict(), "scope": "CPU oracle only; no GPU speedup claim",
                      "result": benchmark(args.layers, args.width, args.pages, args.repetitions)}, indent=2))
