"""Local CPU preparation experiment only; no CUDA or task performance claim."""
import json
import os
from pathlib import Path
import platform
import statistics
import sys
import time
from types import SimpleNamespace
import numpy as np
sys.path.insert(0, '/home/ubuntu/anthology/inference-optimization-1/tasks/hicache-page-writeback/environment/workspace/runtime')
from cpu_bulk import BulkCPU, bulk_cpus
from cpu_placement import choose
from transport import BulkTransport
allowed = os.sched_getaffinity(0)
timing = choose(allowed, allowed)
cpus = bulk_cpus(allowed, timing)
rng = np.random.default_rng(192)
size = 64 << 20
arrays = [rng.integers(0, 65536, size // 2, dtype=np.uint16) for _ in range(4)]
fixture = SimpleNamespace(sources=arrays[:2], initial=arrays[2:])
answers = [a.copy() for a in arrays]
transport = BulkTransport(size)
pool = BulkCPU(cpus)
result = {'no_gpu_execution': True, 'diagnostic_only': True, 'machine': platform.machine(),
          'bytes_per_operation': size * 4, 'bulk_cpus': cpus, 'samples': {}}
try:
    for use_pool in (False, True):
        transport.bulk = pool if use_pool else None
        copies, comparisons = [], []
        for repetition in range(12):
            start = time.perf_counter()
            transport.load(fixture)
            elapsed_copy = time.perf_counter() - start
            start = time.perf_counter()
            if use_pool:
                checks = pool.equal_pairs(zip(arrays, answers))
            else:
                from bytecheck import equal
                checks = [equal(a,b) for a,b in zip(arrays, answers)]
            elapsed_compare = time.perf_counter() - start
            assert all(checks)
            expected = np.concatenate(arrays)
            actual = np.frombuffer(transport.input, dtype=np.uint16)
            assert np.array_equal(actual, expected)
            del actual, expected
            pool.assert_idle()
            if repetition >= 3:
                copies.append(elapsed_copy)
                comparisons.append(elapsed_compare)
        result['samples']['parallel' if use_pool else 'serial'] = {
            'copy_seconds': copies, 'compare_seconds': comparisons,
            'median_copy_seconds': statistics.median(copies),
            'median_compare_seconds': statistics.median(comparisons)}
    result['median_speedup'] = {key: result['samples']['serial']['median_'+key+'_seconds'] /
                               result['samples']['parallel']['median_'+key+'_seconds']
                               for key in ('copy','compare')}
    result['placement'] = pool.diagnostics()
finally:
    pool.close()
    transport.close()
Path(__file__).with_suffix('.json').write_text(json.dumps(result, indent=2)+'\n')
print(json.dumps({k: result[k] for k in ('machine','bytes_per_operation','bulk_cpus','median_speedup')}))
