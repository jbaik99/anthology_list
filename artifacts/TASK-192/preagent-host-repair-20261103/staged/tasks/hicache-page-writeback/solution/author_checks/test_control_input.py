"""Exercise the real buffered C++ command reader without CUDA or root."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

RUNTIME = Path(__file__).resolve().parents[2] / "environment/workspace/runtime"


class ControlInputChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        root = Path(cls.temp.name)
        source = root / "reader.cpp"
        source.write_text('''#include "control.h"
#include <iostream>
int main() {
  try {
    ControlInput input;
    std::string line;
    while (input.line(line)) {
      if (line == "BINARY") {
        char value[4]; input.bytes(value, 4);
        std::cout.write(value, 4);
      } else std::cout << line << '\\n';
    }
    return 0;
  } catch (const std::exception& e) { std::cerr << e.what(); return 2; }
}
''')
        cls.binary = root / "reader"
        subprocess.run(["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-I", str(RUNTIME), str(source), "-o", str(cls.binary)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_read_ahead_preserves_binary_and_following_command(self):
        result = subprocess.run([str(self.binary)], input=b"BINARY\n\x00\n\xffxPING\n",
                                capture_output=True, timeout=5)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b"\x00\n\xffxPING\n")

    def test_truncated_and_oversized_requests_fail(self):
        for value in (b"PI", b"BINARY\nabc", b"x" * 1025 + b"\n"):
            result = subprocess.run([str(self.binary)], input=value, capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 2)

    def test_cpu_placement_uses_distinct_physical_cores_when_available(self):
        import sys
        from unittest import mock
        sys.path.insert(0, str(RUNTIME))
        import cpu_placement
        with mock.patch.object(cpu_placement, "core_key", side_effect=lambda cpu: cpu % 2):
            self.assertEqual(cpu_placement.choose({0, 2, 3}, {0, 2, 3}), (0, 3))
        with self.assertRaises(ValueError):
            cpu_placement.choose({0, 1}, {0})
