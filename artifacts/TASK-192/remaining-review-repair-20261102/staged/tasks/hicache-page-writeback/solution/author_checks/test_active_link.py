"""Compile and execute the actual activation/receipt helpers without CUDA."""
from pathlib import Path
import subprocess
import tempfile
import unittest

TASK=Path(__file__).resolve().parents[2]


class ActiveLink(unittest.TestCase):
    def test_cold_to_active_and_unsupported_hardware_with_actual_helpers(self):
        with tempfile.TemporaryDirectory(prefix='hicache-active-link-') as temporary:
            binary=Path(temporary)/'active-link'
            result=subprocess.run(['g++','-std=c++17','-O2','-Wall','-Wextra','-Werror',
                '-I',str(TASK/'tests/runtime'),str(Path(__file__).with_name('active_link_test.cpp')),
                '-o',str(binary)],capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run([str(binary)],capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('Passed cold-to-active',result.stdout)


if __name__=='__main__':
    unittest.main()
