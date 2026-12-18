"""Exercise the reference packager and request-size dispatch contract."""
import importlib.util
import contextlib
import io
import fcntl
import subprocess
import json
from pathlib import Path
import sys
import tempfile
import shutil
import unittest
from unittest import mock

TASK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TASK / "environment/workspace/runtime"))
import fixtures
from plan import read_submission, select

spec = importlib.util.spec_from_file_location("reference_packager", TASK / "solution/reference/run.py")
reference = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reference)


class ReferencePackage(unittest.TestCase):
    def prepare_workspace(self, root):
        root.mkdir(parents=True, exist_ok=True)
        shutil.copytree(TASK / "environment/workspace/starter", root / "starter")
        return root

    def test_reference_entrypoint_packages_without_starting_nested_evaluation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.prepare_workspace(Path(tmp))
            with mock.patch.object(subprocess, "run", side_effect=AssertionError("Nested evaluation")), \
                 mock.patch.object(reference, "control_submissions", side_effect=AssertionError("Control sweep")), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(reference.main(root), 0)
            files, candidate = read_submission(root / "submission")
            profile = json.loads((TASK / "solution/reference/profile.json").read_text())["profile"]
            entry = {"tma_rows": "direct_private_rows", "vector_128": "direct_vector",
                     "row_owned": "direct_layer_rows16", "identity": "writeback"}[profile]
            self.assertEqual(candidate["default"]["entry"], entry if profile in ("tma_rows", "vector_128") else "writeback")
            if profile == "tma_rows":
                self.assertEqual(set(files), {"kernels.cu", "tma_rows.cuh", "cooperative_rows.cuh", "private_rows.cuh", "plan.json"})
                self.assertEqual(files["tma_rows.cuh"],
                                 (TASK / "solution/reference/tma_rows.cuh").read_text())
                self.assertEqual(files["cooperative_rows.cuh"],
                                 (TASK / "solution/reference/cooperative_rows.cuh").read_text())
                self.assertEqual(candidate, json.loads((TASK / "solution/reference/plan.json").read_text()))
            elif profile == "vector_128":
                self.assertEqual(set(files), {"kernels.cu", "direct_vector.cuh", "plan.json"})
                self.assertEqual(files["direct_vector.cuh"],
                                 (TASK / "solution/comparator/direct_vector.cuh").read_text())
            cutoff = 4 if profile == "row_owned" else 0 if profile == "identity" else 8
            for l, d, p, _, _ in fixtures.cases() + fixtures.regression_cases():
                choice = select(candidate, l, d, p)
                expected = "direct_tma_rows" if profile == "tma_rows" and d == 2048 else entry
                self.assertEqual(choice["entry"], expected if profile in ("tma_rows", "vector_128") or 1 <= p <= cutoff else "writeback")
            self.assertEqual({p.name for p in root.iterdir()}, {"starter", "submission"})

    def test_reference_packaging_does_not_touch_evaluator_reports_or_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reports = root / "reports"
            reports.mkdir()
            (reports / "reward.json").write_text("existing report")
            with (reports / ".lock").open("w") as lock, contextlib.redirect_stdout(io.StringIO()):
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.assertEqual(reference.main(self.prepare_workspace(root / "workspace")), 0)
                self.assertEqual((reports / "reward.json").read_text(), "existing report")
                self.assertEqual(set(p.name for p in reports.iterdir()), {".lock", "reward.json"})

    def test_approved_proposal_retains_every_original_case_in_primary_metric(self):
        expected = {(16,256,4), (16,1024,4), (32,256,8), (32,1024,16),
                    (64,512,16), (16,2048,64), (64,1024,32), (64,1024,64)}
        actual = [c for c in fixtures.cases() if c[4]]
        self.assertEqual(len(actual), 24)
        self.assertEqual({c[:3] for c in actual}, expected)
        for geometry in expected:
            self.assertEqual({c[3] for c in actual if c[:3] == geometry},
                             {"contiguous", "permuted", "scattered"})
        large = [c for c in actual if c[0]*c[1]*c[2]*256 >= 128 << 20]
        self.assertEqual(len(large), 15)
        self.assertFalse(fixtures.regression_cases())
        self.assertEqual(max(l*d*p*256 for l,d,p,_,_ in large), 1 << 30)

    def test_fixed_candidate_and_controls_package_without_altering_starter(self):
        workspace = TASK / "environment/workspace"
        before = {p.name: p.read_bytes() for p in (workspace / "starter").iterdir() if p.is_file()}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reference.package_rows(workspace, root / "submission")
            files, plan = read_submission(root / "submission")
            self.assertIn("subwarp.cuh", files)
            self.assertEqual(files["row_copy.cuh"], (TASK / "solution/reference/row_copy.cuh").read_text())
            self.assertEqual(plan["default"], json.loads(before["plan.json"])["default"])
            self.assertEqual(files["kernels.cu"], before["kernels.cu"].decode() +
                             '\n#include "row_copy.cuh"\n')
            self.assertEqual(files["subwarp.cuh"],
                             (TASK / "solution/comparator/subwarp.cuh").read_text())
            # Exercise the whole supported request-size range and generic L/D.
            # Fallback is the exact starter launch, not an approximation of it.
            for layers in (1, 3, 16, 32, 63, 64):
                for width in (8, 24, 256, 512, 1024, 2048):
                    for pages in range(129):
                        choice = select(plan, layers, width, pages)
                        if 1 <= pages <= 4:
                            self.assertEqual(choice, {"form": "direct", "entry": "direct_layer_rows16",
                                                      "blocks": 128, "threads": 128})
                        else:
                            self.assertEqual(choice, plan["default"])
            controls = dict(reference.control_submissions(workspace, root / "controls"))
            self.assertEqual(set(controls), {"identity", "launch_128", "vector_128", "staged_2"})
            for directory in [root / "submission", *controls.values()]:
                _, recipe = read_submission(directory)
                for l,d,p,_,_ in fixtures.cases() + fixtures.regression_cases():
                    select(recipe, l, d, p)
            self.assertEqual(json.loads((controls["identity"] / "plan.json").read_text()),
                             json.loads(before["plan.json"]))
        self.assertEqual(before, {p.name: p.read_bytes() for p in (workspace / "starter").iterdir() if p.is_file()})
