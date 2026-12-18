"""Check installed runtime files before starting a session.

Hardware admission belongs to validation, where compatibility failures have
their normal diagnostic and host-replacement handling.
"""
import json
import os
from pathlib import Path
import sys


def check_installation(worker=Path("/opt/hicache/worker"),
                       interface=Path("/workspace/writeback_abi.cuh")):
    if not worker.is_file() or not os.access(worker, os.X_OK):
        raise RuntimeError("Missing executable GPU worker")
    if not interface.is_file():
        raise RuntimeError("Missing write-back interface")
    return {"worker": str(worker), "interface": str(interface)}


def main():
    try:
        receipt = check_installation()
    except (OSError, RuntimeError) as error:
        print(json.dumps({"status": "setup_error", "reason": str(error)}), file=sys.stderr)
        return 1
    print(json.dumps({"status": "ready", **receipt}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
