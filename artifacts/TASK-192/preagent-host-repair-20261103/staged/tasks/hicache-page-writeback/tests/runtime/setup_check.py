"""Check installation and GPU admission before an agent session starts.

Deployment requires the runner to retry startup HealthcheckError failures on
a fresh sandbox. Task healthcheck retries alone reuse the incompatible host.
"""
import json
import os
from pathlib import Path
import sys
import tempfile
import time


class HardwareUnsupported(RuntimeError):
    pass


def check_installation(worker=Path("/opt/hicache/worker"),
                       interface=Path("/workspace/writeback_abi.cuh")):
    if not worker.is_file() or not os.access(worker, os.X_OK):
        raise RuntimeError("Missing executable GPU worker")
    if not interface.is_file():
        raise RuntimeError("Missing write-back interface")
    return {"worker": str(worker), "interface": str(interface)}


def check_hardware():
    # Isolated Python excludes the script directory; add only this trusted path.
    runtime = str(Path(__file__).resolve().parent)
    if runtime not in sys.path:
        sys.path.insert(0, runtime)
    from evaluate import EnvironmentUnsupported, preflight_memory
    with tempfile.TemporaryDirectory(prefix="hicache-startup-admission-") as temporary:
        directory = Path(temporary)
        directory.chmod(0o711)
        try:
            checks = preflight_memory(directory, time.monotonic() + 90)
        except EnvironmentUnsupported as error:
            raise HardwareUnsupported(str(error)) from error
    return {"checks": [{key: check[key] for key in ("probe", "outcome", "pcie_link")}
                       for check in checks]}


def main():
    try:
        receipt = check_installation()
        hardware = check_hardware()
    except HardwareUnsupported as error:
        print(json.dumps({"status": "environment_unsupported", "reason": str(error)}), file=sys.stderr)
        return 78
    except (OSError, RuntimeError) as error:
        print(json.dumps({"status": "setup_error", "reason": str(error)}), file=sys.stderr)
        return 1
    print(json.dumps({"status": "ready", **receipt, "hardware": hardware}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
