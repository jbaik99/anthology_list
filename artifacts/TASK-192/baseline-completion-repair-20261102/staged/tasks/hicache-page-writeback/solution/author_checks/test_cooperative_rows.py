"""Byte-check the submitted helpers against a separate scalar copy oracle."""
from pathlib import Path
import subprocess
import tempfile
import unittest

TASK = Path(__file__).resolve().parents[2]


class CooperativeRows(unittest.TestCase):
    def test_all_24_full_payloads_generic_edges_and_missing_completions(self):
        with tempfile.TemporaryDirectory(prefix="hicache-cooperative-") as directory:
            binary = Path(directory) / "cooperative"
            result = subprocess.run([
                "g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wno-unknown-pragmas",
                "-I", str(TASK / "environment/workspace"),
                "-I", str(TASK / "solution/comparator"), "-I", str(TASK / "solution/reference"),
                str(TASK / "solution/author_checks/direct_methods_test.cpp"), "-o", str(binary),
            ], capture_output=True, text=True, timeout=180)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([str(binary), "--cooperative"], capture_output=True,
                                    text=True, timeout=300)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("including all 24 full payloads; rejected four negative controls", result.stdout)
