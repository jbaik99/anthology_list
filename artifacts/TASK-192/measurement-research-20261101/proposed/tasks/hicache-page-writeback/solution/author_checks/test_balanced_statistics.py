"""Noise regressions use complete synthetic raw pairs, never GPU claims."""
import importlib.util
import json
import math
from pathlib import Path
import sys
import unittest

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "environment/workspace/runtime"))
from timing_stats import pair_count, summarize_pairs


def pairs(ratios, bias=1):
    return [{"order": [i % 2, 1 - i % 2], "runs": {
        "0": {"seconds": r * (bias if i % 2 == 0 else 1)},
        "1": {"seconds": 1 if i % 2 == 0 else bias}}}
        for i, r in enumerate(ratios)]


class BalancedStatistics(unittest.TestCase):
    def test_order_penalty_and_two_spikes_cannot_set_a_twelve_sample_order(self):
        raw = pairs([1.] * 24, bias=1.5)
        # Reproduce the latest QA's two ~92us candidate / ~51us baseline calls.
        for i in (0, 2):
            raw[i]["runs"]["1"]["seconds"] *= 92 / 51
        summary = summarize_pairs(raw)
        self.assertAlmostEqual(summary["speedup"], 1.)
        self.assertEqual(summary["pairs_per_order"], 12)
        self.assertEqual(summary["latency_quantile"], .25)
        self.assertEqual(len(raw), 24)

    def test_fast_and_slow_tails_are_treated_symmetrically(self):
        raw = pairs([.01, .01, 100., 100.] + [1.] * 20)
        self.assertAlmostEqual(summarize_pairs(raw)["speedup"], 1.)
        inverted = [{"order": p["order"], "runs": {
            "0": p["runs"]["1"], "1": p["runs"]["0"]}} for p in raw]
        self.assertAlmostEqual(summarize_pairs(inverted)["speedup"], 1.)

    def test_genuine_sustained_slowdown_is_retained(self):
        self.assertAlmostEqual(summarize_pairs(pairs([.8] * 24))["speedup"], .8)

    def test_unbalanced_nonfinite_and_nonpositive_timings_fail(self):
        for raw in (pairs([1.] * 23), pairs([0.] * 24), pairs([math.inf] * 24), pairs([math.nan] * 24)):
            with self.assertRaises(ValueError):
                summarize_pairs(raw)

    def test_geometry_budgets_are_fixed_and_both_orders_receive_equal_counts(self):
        settings = json.loads((TASK / "environment/workspace/runtime/settings.json").read_text())
        self.assertEqual(pair_count(settings, 1 << 20), 192)
        self.assertEqual(pair_count(settings, 4 << 20), 192)
        self.assertEqual(pair_count(settings, 16 << 20), 48)
        self.assertEqual(pair_count(settings, 32 << 20), 48)
        self.assertEqual(pair_count(settings, 128 << 20), 12)
        self.assertEqual(pair_count(settings, 1 << 30, True), 6)


class ResultMapping(unittest.TestCase):
    def test_installed_helpers_match_and_normalization_is_identical(self):
        path = TASK / "environment/trusted/result_writer.py"
        self.assertEqual(path.read_bytes(), (TASK / "tests/trusted/result_writer.py").read_bytes())
        spec = importlib.util.spec_from_file_location("trusted_result_writer", path)
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        target = json.loads((TASK / "solution/qualification/target.json").read_text())["target_speedup"]
        self.assertEqual(helper.TARGET_SPEEDUP, target)
        for speedup in (.9, 1., 1.03, 1.1, 1.2):
            self.assertAlmostEqual(helper.finalize({"invalid": 0, "speedup": speedup})["reward"],
                                   max(0, min(1, (speedup - 1) / (target - 1))))
        self.assertEqual(helper.finalize({"invalid": 1, "speedup": 1.2})["reward"], 0)
        settings = json.loads((TASK / "environment/workspace/runtime/settings.json").read_text())
        self.assertNotIn("target_speedup", settings)


if __name__ == "__main__":
    unittest.main()
