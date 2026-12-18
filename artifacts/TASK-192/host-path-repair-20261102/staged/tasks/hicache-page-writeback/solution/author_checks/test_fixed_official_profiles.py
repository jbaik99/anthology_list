"""Exercise fixed packaging and reject stale/incomplete official evidence."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "solution/qualification"))
import fixed_profiles
import official_evidence
from plan import read_submission, select
from timing_stats import pair_count, protocol_receipt
from stability import CONTROL_PAIRS, summarize_identity, summarize_controls


class FixedPackaging(unittest.TestCase):
    def test_all_profiles_preserve_baseline_and_support_the_entire_page_range(self):
        workspace = TASK / "environment/workspace"
        baseline = read_submission(workspace / "starter")
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "submission"
            for name, entry in (("identity", "writeback"), ("vector_128", "direct_vector"),
                                ("tma_rows", "direct_tma_rows")):
                fixed_profiles.package(workspace, directory, TASK / "solution", name)
                files, plan = read_submission(directory)
                if name == "identity":
                    self.assertEqual(files["kernels.cu"], baseline[0]["kernels.cu"])
                    self.assertEqual(plan, baseline[1])
                for layers in (1, 7, 16, 32, 64):
                    for width in (8, 24, 256, 768, 1024, 2048):
                        for pages in range(129):
                            e = select(plan, layers, width, pages)
                            self.assertEqual(e["entry"], entry if name in ("tma_rows", "vector_128") or 1 <= pages <= 8 else "writeback")
            self.assertEqual(read_submission(workspace / "starter"), baseline)
            with self.assertRaises(ValueError):
                fixed_profiles.package(workspace, directory, TASK / "solution", "auto-best")


def synthetic_report():
    runtime = TASK / "environment/workspace/runtime"
    settings = json.loads((runtime / "settings.json").read_text())
    output = {"status": "valid", "timing_representative": True,
              "timing_protocol": protocol_receipt(runtime, settings),
              "submission_sha256": "SYNTHETIC", "baseline_sha256": "SYNTHETIC-BASELINE",
              "hardware": {"gpu": {"stdout": "GPU UUID : GPU-synthetic-0"}}, "cases": []}
    for l, d, p, k, measured in official_evidence.cases() + official_evidence.regression_cases():
        large = (l, d, p, k) in {s[:4] for s in official_evidence.regression_cases()}
        count = pair_count(settings, 2*l*d*p*64*2, large) if measured else 1
        pairs = [{"order": [i % 2, 1 - i % 2], "runs": {
            "0": {"seconds": .01}, "1": {"seconds": .01}}} for i in range(count)]
        output["cases"].append({"L": l, "D": d, "pages": p, "mapping": k,
            "measured": measured, "scored": measured and not large,
            "role": "regression" if large else "performance" if measured else "correctness",
            "warmup_pairs": pairs[:2] if measured else [], "pairs": pairs, "speedup": 1.})
    output["stability_controls"] = []
    geometries = {(l, d) for l, d, p, k, measured in official_evidence.cases() if measured}
    for l, d in sorted(geometries):
        pages = max(p for ll, dd, p, k, measured in official_evidence.cases()
                    if measured and (ll, dd) == (l, d))
        for phase in ("before", "after"):
            count = pair_count(settings, 2*l*d*pages*64*2)
            raw = [{"order": [i % 2, 1-i % 2], "runs": {
                "0": {"seconds": .01}, "1": {"seconds": .01}}} for i in range(count)]
            output["stability_controls"].append({"L": l, "D": d, "pages": pages,
                "mapping": "contiguous", "phase": phase, "trusted_only": True,
                "warmup_pairs": raw[:2], "pairs": raw, "summary": summarize_identity(raw, count)})
    output["stability_summary"] = summarize_controls(output["stability_controls"])
    return output


class OfficialEvidence(unittest.TestCase):
    def test_a_self_consistent_old_receipt_cannot_qualify_the_new_allocator(self):
        import hashlib
        def old_protocol(index, report):
            receipt = report["timing_protocol"]
            receipt["version"] = "trusted-order-paired-median-v12"
            receipt.pop("sha256")
            receipt["sha256"] = hashlib.sha256(json.dumps(receipt, sort_keys=True).encode()).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "Old timing protocol"):
                official_evidence.read_collection(self.collection(Path(tmp), old_protocol))

    def collection(self, directory, mutate=lambda i, r: None):
        path = directory / "SYNTHETIC-NOT-GPU.zip"
        with zipfile.ZipFile(path, "w") as z:
            for i in range(6):
                report = synthetic_report()
                report["hardware"]["gpu"]["stdout"] = f"GPU UUID : GPU-synthetic-{i}"
                mutate(i, report)
                z.writestr(f"run-{i}/verifier/details.json", json.dumps(report))
                z.writestr(f"run-{i}/verifier/reward.json", json.dumps({"invalid": 0, "speedup": 1., "reward": 0.}))
        return path

    def test_accepts_complete_consistent_raw_pairs_and_retains_orders(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = official_evidence.read_collection(self.collection(Path(tmp)))
            self.assertEqual(len(report["gpu_uuids"]), 6)
            self.assertEqual(len(report["evaluations"][0]["per_case"]), 24)
            compared = official_evidence.compare(report, report, report)
            self.assertEqual(compared["signed_identity_range"], [0, 0])
            self.assertFalse(compared["gap_exceeds_ten_times_identity_deviation"])

    def test_missing_pairs_or_reused_gpu_cannot_qualify(self):
        for mutate in (lambda i, r: r["cases"][4]["pairs"].pop(),
                       lambda i, r: r["hardware"]["gpu"].update(stdout="GPU UUID : GPU-same"),
                       lambda i, r: r.pop("timing_protocol"),
                       lambda i, r: r.pop("stability_controls"),
                       lambda i, r: r["stability_controls"][0].update(trusted_only=False)):
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises((ValueError, KeyError)):
                    official_evidence.read_collection(self.collection(Path(tmp), mutate))

    def test_different_timing_protocols_cannot_be_combined(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = official_evidence.read_collection(self.collection(Path(tmp)))
            changed = copy.deepcopy(report)
            changed["protocol_sha256"] = "OTHER-PROTOCOL"
            with self.assertRaises(ValueError):
                official_evidence.compare(report, changed, report)

    def test_nonrepresentative_or_unlabelled_link_cannot_qualify(self):
        for mutate in (lambda i, r: r.update(timing_representative=False),
                       lambda i, r: r.pop('timing_representative'),
                       lambda i, r: r.update(pcie_link_warning='Gen4 x16')):
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaisesRegex(ValueError, 'representative Gen5'):
                    official_evidence.read_collection(self.collection(Path(tmp), mutate))

    def test_regressing_vector_cannot_make_the_reference_gap_look_larger(self):
        with tempfile.TemporaryDirectory() as tmp:
            identity = official_evidence.read_collection(self.collection(Path(tmp)))
        vector, reference = copy.deepcopy(identity), copy.deepcopy(identity)
        for report, value in ((vector, .8), (reference, 1.01)):
            for row in report['evaluations']:
                row['speedup'] = value
                row['per_case'] = {key: value for key in row['per_case']}
        comparison = official_evidence.compare(identity, vector, reference)
        self.assertAlmostEqual(comparison['reference_min_minus_best_baseline_or_vector_max'], .01)
        for value in comparison['per_case_reference_min_minus_best_baseline_or_vector_max'].values():
            self.assertAlmostEqual(value, .01)


if __name__ == "__main__":
    unittest.main()
