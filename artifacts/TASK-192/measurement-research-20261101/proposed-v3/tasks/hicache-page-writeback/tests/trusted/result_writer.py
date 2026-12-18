"""Trusted result formatting, installed outside the submission workspace."""
import json
import math
import sys

TARGET_SPEEDUP = 1.10


def finalize(result):
    result = dict(result)
    if result["invalid"] not in (0, 1):
        raise ValueError("Invalid result status")
    speedup = result["speedup"]
    if not math.isfinite(speedup) or speedup < 0:
        raise ValueError("Invalid speedup")
    result["reward"] = (0.0 if result["invalid"] else
                        max(0.0, min(1.0, (speedup - 1.0) / (TARGET_SPEEDUP - 1.0))))
    return result


if __name__ == "__main__":
    print(json.dumps(finalize(json.load(sys.stdin)), allow_nan=False))
