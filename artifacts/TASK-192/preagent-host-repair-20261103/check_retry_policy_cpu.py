"""Run dependency-free policy tests from the real staged runner test module.

This does not execute Harbor's retry queue or allocate a sandbox. The prepared
HarborRetryLoopTest cases need the private pinned Harbor dependency in runner CI.
"""
import ast
import importlib.util
from pathlib import Path
import sys
from types import ModuleType
import unittest

ROOT = Path(__file__).resolve().parent / "staged"
runtime_paths = ModuleType("runtime_paths")
runtime_paths.ROOT = ROOT
sys.modules["runtime_paths"] = runtime_paths
path = ROOT / "tools/trial-runner/trial_retry.py"
spec = importlib.util.spec_from_file_location("trial_retry", path)
retry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(retry)
sys.modules["trial_retry"] = retry

source = ast.parse((path.parent / "test_trial_retry.py").read_text())
selected = []
for node in source.body:
    if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "RETRY" for t in node.targets):
        selected.append(node)
    elif isinstance(node, ast.FunctionDef) and node.name in {"_included", "_retry_window"}:
        selected.append(node)
    elif isinstance(node, ast.ClassDef) and node.name in {"FlagsTest", "BackoffTest"}:
        selected.append(node)
namespace = {"unittest": unittest, "trial_retry": retry,
             "INFRA_ERRORS": retry._infra.INFRA_ERRORS, "__name__": "runner_policy_cpu"}
exec(compile(ast.Module(body=selected, type_ignores=[]), str(path.parent / "test_trial_retry.py"), "exec"), namespace)
suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(namespace[name])
                           for name in ("FlagsTest", "BackoffTest"))
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(not result.wasSuccessful())
