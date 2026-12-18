"""Synthetic evidence only: reject misleading reward/headroom conclusions."""
import copy
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "qualification"))
import review_evidence as evidence
from test_transfer_probe import records


class ReviewEvidence(unittest.TestCase):
    def report(self, host, identity=1., vector=1.06, reference=1.16):
        probe = evidence.probe
        ratios = {"identity": identity, "vector_128": vector, "reference_rows16": reference}
        def matrix(shapes, count):
            result = records(shapes, ratios, count)
            for row in result.values():
                for values in row.values():
                    for i, pair in enumerate(values["pairs"]):
                        pair["seed"] = i
            return result
        return {"status": "recovery_comparison_complete", "target_speedup": 1.10,
                "source_sha256": "fixed-source", "runtime_sha256": "fixed-runtime",
                "reference_sha256": "fixed-reference", "plans": {"fixed": True},
                "hardware": {"gpu": {"stdout": f"GPU UUID : GPU-{host}\n"}},
                "controls": [{"name": name, "rejected": "expected failure"} for name in probe.q.NEGATIVES],
                "disqualified": {}, "edges": [{"correct": True}],
                "proposal_extra": matrix(probe.PROPOSAL_EXTRA, 1),
                "recovery_initial": matrix(probe.PERFORMANCE, probe.RECOVERY_PAIRS),
                "recovery_confirmation": matrix(probe.PERFORMANCE, probe.CONFIRM_PAIRS)}

    def analyze(self, reports):
        # Exercise the real calculation using fewer deterministic resamples;
        # every synthetic per-case sample is constant in these tests.
        original = evidence.probe.confidence_bounds
        with mock.patch.object(evidence.probe, "confidence_bounds",
                               side_effect=lambda r, n, samples=2000, relative_to=None:
                               original(r, n, 16, relative_to)):
            return evidence.analyze(reports)

    def test_separated_reference_and_identity_must_both_pass(self):
        result = self.analyze([self.report("a"), self.report("b"), self.report("c")])
        self.assertTrue(result["timing_major_pass"])
        self.assertTrue(result["headroom_major_pass"])
        self.assertTrue(result["ready_for_official_validation"])

    def test_old_vector_overlapping_reference_cannot_qualify_at_old_target(self):
        reports = [self.report("a", vector=1.081, reference=1.079), self.report("b"), self.report("c")]
        for report in reports:
            report["target_speedup"] = 1.05
        result = self.analyze(reports)
        self.assertTrue(result["timing_major_pass"])
        self.assertFalse(result["headroom_major_pass"])

    def test_one_bad_host_or_noisy_identity_fails_whole_evidence(self):
        for bad in (self.report("b", identity=1.005), self.report("b", reference=1.075)):
            self.assertFalse(self.analyze([self.report("a"), self.report("e"), bad])["ready_for_official_validation"])

    def test_repeated_host_stale_reference_missing_case_or_pair_are_rejected(self):
        first = self.report("a")
        variants = [self.report("a"), self.report("b"), self.report("c"), self.report("d")]
        variants[1]["reference_sha256"] = "old-reference"
        variants[2]["recovery_confirmation"].pop(next(iter(variants[2]["recovery_confirmation"])))
        next(iter(variants[3]["recovery_confirmation"].values()))["reference_rows16"]["pairs"].pop()
        for bad in variants:
            with self.assertRaises(ValueError):
                self.analyze([copy.deepcopy(first), self.report("e"), bad])

    def test_only_inflating_target_does_not_make_reference_attain_it(self):
        reports = [self.report("a"), self.report("b"), self.report("c")]
        for report in reports:
            report["target_speedup"] = 1.30
        self.assertFalse(self.analyze(reports)["headroom_major_pass"])
