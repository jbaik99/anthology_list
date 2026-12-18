"""Synchronous CPU bulk work on cores separate from the timed processes."""
import ctypes
import os
from concurrent.futures import ThreadPoolExecutor, wait

from bytecheck import equal
from cpu_placement import core_key


def bulk_cpus(available, timing_cpus, maximum=4):
    if maximum <= 0:
        return []
    used = {core_key(cpu) for cpu in timing_cpus}
    result = []
    for cpu in sorted(available):
        key = core_key(cpu)
        if key not in used:
            result.append(cpu)
            used.add(key)
            if len(result) == maximum:
                break
    return result


def _copy(operation):
    destination, source, size = operation
    ctypes.memmove(destination, source, size)


def _equal(operation):
    return equal(*operation)


class BulkCPU:
    def __init__(self, cpus):
        self.cpus = tuple(cpus)
        self.pending = []
        self.running = False
        self.affinity_errors = []
        self.pool = None
        if self.cpus:
            assignments = iter(self.cpus)

            def initialize():
                cpu = next(assignments)
                try:
                    os.sched_setaffinity(0, {cpu})
                except OSError as error:
                    # Correctness does not depend on optional setup affinity.
                    # No task result or host admission is selected by this.
                    self.affinity_errors.append({'cpu': cpu, 'errno': error.errno})

            self.pool = ThreadPoolExecutor(max_workers=len(self.cpus), initializer=initialize)

    def _run(self, function, operations):
        self.assert_idle()
        self.running = True
        try:
            if self.pool is None:
                return [function(operation) for operation in operations]
            for operation in operations:
                self.pending.append(self.pool.submit(function, operation))
            return [future.result() for future in self.pending]
        finally:
            # Even a failed check must join all reads before buffers are reused.
            wait(self.pending)
            self.pending = []
            self.running = False

    def copy_ranges(self, operations):
        self._run(_copy, operations)

    def equal_pairs(self, operations):
        return self._run(_equal, operations)

    def assert_idle(self):
        if self.running:
            raise RuntimeError('CPU preparation/inspection overlaps the timed operation')

    def diagnostics(self):
        return {'cpus': list(self.cpus), 'workers': len(self.cpus),
                'affinity_errors': self.affinity_errors, 'synchronous': True}

    def close(self):
        if self.pool is not None:
            self.pool.shutdown(wait=True)
            self.pool = None
