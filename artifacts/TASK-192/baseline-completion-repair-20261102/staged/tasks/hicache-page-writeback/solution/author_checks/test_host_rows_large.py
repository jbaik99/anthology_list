"""Exercise every large regression geometry with actual bytes on CPU."""
from pathlib import Path
import subprocess
import tempfile
import unittest

TASK = Path(__file__).resolve().parents[2]


class HostRowsLarge(unittest.TestCase):
    def test_full_sized_large_outputs_sources_mappings_and_guards(self):
        with tempfile.TemporaryDirectory(prefix="hicache-host-rows-large-") as directory:
            binary = Path(directory) / "fused-large"
            build = subprocess.run([
                "g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wno-unknown-pragmas",
                "-I", str(TASK / "environment/workspace"),
                "-I", str(TASK / "solution/comparator"),
                "-I", str(TASK / "solution/reference"),
                str(TASK / "solution/author_checks/direct_methods_test.cpp"), "-o", str(binary),
            ], capture_output=True, text=True, timeout=120)
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(binary), "--large", "--host-rows"], capture_output=True,
                                 text=True, timeout=300)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("Passed 15 full-sized large CPU scenarios", run.stdout)
