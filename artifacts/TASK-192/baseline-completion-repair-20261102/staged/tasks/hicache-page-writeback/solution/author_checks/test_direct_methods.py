"""Run the actual indexing source on CPU; CUDA ordering/performance are untested."""
from pathlib import Path
import subprocess
import tempfile
import unittest

TASK = Path(__file__).resolve().parents[2]


class DirectMethods(unittest.TestCase):
    def test_full_bytes_guards_mappings_tails_and_duplicate_sources(self):
        with tempfile.TemporaryDirectory(prefix="hicache-direct-cpu-") as directory:
            binary = Path(directory) / "direct-methods"
            build = subprocess.run([
                "g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wno-unknown-pragmas",
                "-I", str(TASK / "environment/workspace"),
                "-I", str(TASK / "solution/comparator"),
                "-I", str(TASK / "solution/reference"),
                str(TASK / "solution/author_checks/direct_methods_test.cpp"), "-o", str(binary),
            ], capture_output=True, text=True, timeout=120)
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(binary)], capture_output=True, text=True, timeout=120)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("Passed 152 CPU scenarios, thirteen execution paths each", run.stdout)
            self.assertIn("Passed 3 original eight-page TMA scenarios", run.stdout)
