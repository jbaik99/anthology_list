"""Frozen historical small-request diagnostics, outside the official task scope.

Retained author tools analyze their original matrix. They do not define the
current official workload or establish the current task's qualification.
"""
from fixtures import cases as official_cases

GEOMETRIES = tuple((l, d, p) for l in (16, 64) for d in (256, 1024) for p in (1, 4))
REGRESSION_GEOMETRIES = ((32, 1024, 16), (64, 512, 16), (16, 2048, 64),
                         (64, 1024, 32), (64, 1024, 64))


def cases(quick=False):
    edges = [case for case in official_cases(quick) if not case[4]]
    geometries = (GEOMETRIES[0], GEOMETRIES[-1]) if quick else GEOMETRIES
    modes = ("scattered",) if quick else ("contiguous", "permuted", "scattered")
    return edges + [(l, d, p, mode, True) for l, d, p in geometries for mode in modes]


def regression_cases():
    return [(l, d, p, mode, True) for l, d, p in REGRESSION_GEOMETRIES
            for mode in ("contiguous", "permuted", "scattered")]
