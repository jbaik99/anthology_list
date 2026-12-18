"""Prepare an isolated review patch; never edit the frozen checkout."""
import difflib
import io
from pathlib import Path
import subprocess
import tarfile

REPO = Path('/home/ubuntu/anthology/inference-optimization-1')
ROOT = Path(__file__).resolve().parent
PREFIX = Path('tasks/hicache-page-writeback')
DEST = ROOT / 'proposed-v3'

SCHEDULER = '''"""Predeclared, balanced randomized orders; independent of measured results."""
import hashlib
import json
import random


def balanced_orders(count, key, *, allow_single=False):
    if type(count) is not int or count < 0 or (count % 2 and not (allow_single and count == 1)):
        raise ValueError("Require a fixed nonnegative even pair count")
    seed = hashlib.sha256(json.dumps(key, sort_keys=True).encode()).digest()
    rng = random.Random(seed)
    result = []
    # Each four-pair block has two occurrences of each first module. The last
    # two-pair block and correctness-only single pair are explicitly handled.
    for start in range(0, count, 4):
        length = min(4, count - start)
        first = [0, 1] * (length // 2) if length != 1 else [rng.randrange(2)]
        rng.shuffle(first)
        result.extend((module, 1 - module) for module in first)
    return result
'''

TESTS = '''"""Regression checks for the proposed ordering and preparation correction."""
import importlib.util
from pathlib import Path
import sys
import unittest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "environment/workspace/runtime"))
import evaluate
from timing_order import balanced_orders
from timing_stats import summarize_pairs, protocol_receipt


class BalancedPreparation(unittest.TestCase):
    def test_both_calls_refresh_transport_before_worker_preparation(self):
        operations = []
        class Fixture:
            @property
            def expected(self):
                operations.append("private-oracle")
            src_pages = b"source"
            dst_pages = b"destination"
        class Transport:
            def load(self, fixture):
                operations.append("transport")
        worker = object.__new__(evaluate.Worker)
        worker.loaded_fixture = None
        worker.transport = Transport()
        worker.send = lambda value: operations.append("worker-request")
        worker.line = lambda: b"PREPARED\\n"
        fixture = Fixture()
        worker.prepare(fixture)
        first = list(operations)
        operations.clear()
        worker.prepare(fixture)
        self.assertEqual(first, operations)
        self.assertEqual(operations[:2], ["private-oracle", "transport"])


class PredeclaredOrder(unittest.TestCase):
    def test_balanced_in_each_block_and_for_complete_run(self):
        for count in (0, 2, 6, 12, 48, 192):
            for seed in range(100):
                orders = balanced_orders(count, [seed, "fixed geometry"])
                self.assertEqual(len(orders), count)
                self.assertEqual(sum(o[0] == 0 for o in orders), count // 2)
                for start in range(0, count, 4):
                    block = orders[start:start+4]
                    self.assertEqual(sum(o[0] == 0 for o in block), len(block) // 2)
                self.assertTrue(all(set(o) == {0, 1} for o in orders))

    def test_reproducible_without_a_timing_or_submission_argument(self):
        self.assertEqual(balanced_orders(192, [1, 2, "timed"]),
                         balanced_orders(192, [1, 2, "timed"]))
        self.assertGreater(len({tuple(balanced_orders(48, [seed])) for seed in range(20)}), 10)

    def test_single_correctness_pair_requires_explicit_permission(self):
        for value in (-2, 1, 3, True, 1.0):
            with self.assertRaises(ValueError):
                balanced_orders(value, "key")
        self.assertEqual(len(balanced_orders(1, "edge", allow_single=True)), 1)

    def test_fixed_latency_ratio_and_every_observation_are_preserved(self):
        for seed in range(100):
            orders = balanced_orders(48, [seed])
            pairs = [{"order": list(order), "runs": {
                "0": {"seconds": .0015}, "1": {"seconds": .001}}} for order in orders]
            self.assertAlmostEqual(summarize_pairs(pairs)["speedup"], 1.5)
            self.assertEqual(len(pairs), 48)

    def test_both_runtime_receipts_bind_the_new_schedule(self):
        import json
        paths = [TASK / "environment/workspace/runtime", TASK / "tests/runtime"]
        receipts = [protocol_receipt(p, json.loads((p/"settings.json").read_text())) for p in paths]
        self.assertEqual(receipts[0], receipts[1])
        self.assertIn("timing_order.py", receipts[0]["source_sha256"])
        self.assertEqual(receipts[0]["version"], "trusted-identity-quantile-v5")


if __name__ == "__main__":
    unittest.main()
'''


def replace_once(text, before, after):
    if before.startswith(' '):
        before, after = '\n' + before, '\n' + after
    if text.count(before) != 1:
        raise ValueError('Expected one exact edit anchor: ' + before[:100])
    return text.replace(before, after, 1)


def main():
    if DEST.exists():
        raise SystemExit('Existing proposal preserved; choose a new destination before rebuilding')
    data = subprocess.check_output(['git', 'archive', 'HEAD', str(PREFIX)], cwd=REPO)
    DEST.mkdir()
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        archive.extractall(DEST)
    task = DEST / PREFIX
    for runtime in (task/'environment/workspace/runtime', task/'tests/runtime'):
        (runtime/'timing_order.py').write_text(SCHEDULER)
        path = runtime/'evaluate.py'
        text = path.read_text()
        text = replace_once(text,
            '        if fixture is not self.loaded_fixture:\n            self.loaded_fixture = None\n            self.transport.load(fixture)\n            fixture.expected  # build private references outside the timed call\n            self.loaded_fixture = fixture\n',
            '        # Materialize private references before the identical CPU transport\n        # refresh used by BOTH modules. Neither operation is timed.\n        self.loaded_fixture = None\n        fixture.expected\n        self.transport.load(fixture)\n        self.loaded_fixture = fixture\n')
        text = replace_once(text,
            '    from timing_stats import pair_count\n    repetitions = pair_count',
            '    from timing_stats import pair_count\n    from timing_order import balanced_orders\n    repetitions = pair_count')
        text = replace_once(text,
            '        for repetition in range(CONTROL_WARMUPS + repetitions):\n',
            '        order_key = [report.get("fixture_seed", 0), "identity", phase, l, d, pages]\n        orders = ([(i % 2, 1 - i % 2) for i in range(CONTROL_WARMUPS)] +\n                  balanced_orders(repetitions, order_key + ["timed"]))\n        for repetition in range(CONTROL_WARMUPS + repetitions):\n')
        text = replace_once(text,
            '            order = (0, 1) if repetition % 2 == 0 else (1, 0)\n',
            '            order = orders[repetition]\n')
        text = replace_once(text,
            '                from timing_stats import pair_count, summarize_pairs\n',
            '                from timing_stats import pair_count, summarize_pairs\n                from timing_order import balanced_orders\n')
        text = replace_once(text,
            '                for repetition in range(warmups + repetitions):\n',
            '                order_key = [report.get("fixture_seed", 0), l, d, pages, kind]\n                orders = ([(i % 2, 1 - i % 2) for i in range(warmups)] +\n                          balanced_orders(repetitions, order_key + ["timed"], allow_single=not measured))\n                for repetition in range(warmups + repetitions):\n')
        text = replace_once(text,
            '                    order = (0, 1) if repetition % 2 == 0 else (1, 0)\n',
            '                    order = orders[repetition]\n')
        path.write_text(text)
        path = runtime/'timing_stats.py'
        text = path.read_text().replace('trusted-identity-quantile-v4', 'trusted-identity-quantile-v5')
        text = replace_once(text,
            '("worker.cpp", "wake.cu", "timing_stats.py", "fixtures.py", "stability.py")',
            '("worker.cpp", "wake.cu", "timing_stats.py", "timing_order.py", "fixtures.py", "stability.py")')
        path.write_text(text)
    path = task/'solution/qualification/official_evidence.py'
    path.write_text(path.read_text().replace('trusted-identity-quantile-v4', 'trusted-identity-quantile-v5'))
    path = task/'task.toml'
    text = path.read_text().replace('order-balanced trimmed-log paired complete-call ratios',
                                  'ratios of fixed 25th-percentile complete-call latencies over balanced orders')
    text = text.replace('mean of median candidate complete-call latencies',
                        'mean of 25th-percentile candidate complete-call latencies')
    text = text.replace('divided by median candidate complete-call time',
                        'divided by 25th-percentile candidate complete-call time')
    path.write_text(text)
    (task/'solution/author_checks/test_order_preparation.py').write_text(TESTS)
    patches = []
    for path in sorted(task.rglob('*')):
        if not path.is_file():
            continue
        relative = path.relative_to(DEST)
        old = REPO / relative
        after = path.read_bytes()
        before = old.read_bytes() if old.exists() else b''
        if before == after:
            continue
        patches.extend(difflib.unified_diff(before.decode().splitlines(keepends=True),
            after.decode().splitlines(keepends=True),
            fromfile='a/'+str(relative) if old.exists() else '/dev/null', tofile='b/'+str(relative)))
    (ROOT/'proposed-measurement.patch').write_text(''.join(patches))
    print(ROOT/'proposed-measurement.patch')


if __name__ == '__main__':
    main()
