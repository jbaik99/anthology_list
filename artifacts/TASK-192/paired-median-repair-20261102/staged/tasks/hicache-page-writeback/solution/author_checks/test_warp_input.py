"""Check actual warp gather addresses and delayed buffer ownership on CPU."""
from pathlib import Path
import subprocess
import tempfile
import unittest

TASK = Path(__file__).resolve().parents[2]


class WarpInput(unittest.TestCase):
    def test_full_bytes_maps_guards_and_missing_waits(self):
        with tempfile.TemporaryDirectory(prefix="hicache-warp-input-") as directory:
            binary = Path(directory) / "warp-input"
            build = subprocess.run([
                "g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wno-unknown-pragmas",
                "-I", str(TASK / "environment/workspace"),
                "-I", str(TASK / "solution/comparator"),
                "-I", str(TASK / "solution/reference"),
                str(TASK / "solution/author_checks/direct_methods_test.cpp"), "-o", str(binary),
            ], capture_output=True, text=True, timeout=120)
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(binary), "--warp-input"], capture_output=True,
                                 text=True, timeout=180)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("Passed 171 warp-input byte scenarios and four negative controls", run.stdout)


if __name__ == "__main__":
    unittest.main()
