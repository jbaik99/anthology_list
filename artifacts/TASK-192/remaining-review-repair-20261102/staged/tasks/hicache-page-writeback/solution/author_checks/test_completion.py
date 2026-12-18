"""CPU execution of the exact completion helper; no CUDA driver is loaded."""
import os
import json
import sys
from pathlib import Path
import subprocess
import tempfile
import unittest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK/'environment/workspace/runtime'))
from evaluate import Worker


class Completion(unittest.TestCase):
    def test_both_streams_errors_pending_and_final_barrier(self):
        cuda = Path(os.environ.get('HICACHE_CUDA_INCLUDE', '/usr/local/cuda/include'))
        with tempfile.TemporaryDirectory(prefix='hicache-completion-') as temporary:
            binary = Path(temporary)/'completion'
            result = subprocess.run(['g++','-std=c++17','-O2','-Wall','-Wextra','-Werror',
                '-I',str(cuda),'-I',str(TASK/'tests/runtime'),
                str(Path(__file__).with_name('completion_test.cpp')),'-o',str(binary)],
                capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            result = subprocess.run([str(binary)],capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('Passed 8 completion scenarios',result.stdout)

    def test_context_flags_are_diagnostic_without_becoming_a_host_gate(self):
        with tempfile.TemporaryDirectory(prefix='hicache-context-receipt-') as temporary:
            worker = Worker.__new__(Worker)
            worker.ping_seconds, worker.blocking_ping_seconds = [], []
            worker.device = 'CPU-TEST'
            worker.timing_placement = None
            worker.settings = {'timing_mode': 'armed'}
            worker.bulk = None
            worker.stderr_path = Path(temporary)/'worker.log'
            for scheduling in (0, 1, 4):
                receipt = {'flags': 8 | scheduling, 'scheduling': scheduling}
                worker.stderr_path.write_text('CONTEXT '+json.dumps(receipt)+'\n')
                self.assertEqual(worker.diagnostics()['cuda_context'], receipt)

    def test_timed_calls_use_the_same_completion_and_inspection_keeps_context_sync(self):
        for runtime in ('environment/workspace/runtime','tests/runtime'):
            source=(TASK/runtime/'worker.cpp').read_text()
            self.assertEqual(source.count('check(completion::wait(compute, copies));'),2)
            self.assertEqual(source.count('check(completion::wait(compute, copies));\n'
                '    std::cout << "DONE\\n" << std::flush;'),2)
            inspection=source.split('  void inspect() {',1)[1]
            self.assertTrue(inspection.lstrip().startswith('check(cuCtxSynchronize());'))


if __name__ == '__main__':
    unittest.main()
