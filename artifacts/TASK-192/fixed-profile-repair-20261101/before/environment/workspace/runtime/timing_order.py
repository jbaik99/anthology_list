"""Predeclared, balanced randomized orders; independent of measured results."""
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
