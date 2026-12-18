"""Read-only prerequisites for the native UVM guard, with exact access errors."""
import errno
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

PATHS = (
    "/sys/module/nvidia/version", "/sys/module/nvidia/srcversion",
    "/sys/module/nvidia/notes/.note.gnu.build-id",
    "/sys/module/nvidia_uvm/version", "/sys/module/nvidia_uvm/srcversion",
    "/sys/module/nvidia_uvm/notes/.note.gnu.build-id",
    "/proc/driver/nvidia/version", "/proc/devices",
)


def read_identity(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
        try:
            value = os.read(fd, 65537)
            info = os.fstat(fd)
        finally:
            os.close(fd)
        return {"readable": True, "mode": oct(stat.S_IMODE(info.st_mode)),
                "uid": info.st_uid, "gid": info.st_gid, "truncated": len(value) > 65536,
                "content": value[:65536].decode("utf-8", errors="backslashreplace")}
    except OSError as exc:
        return {"readable": False, "errno": exc.errno,
                "error_name": errno.errorcode.get(exc.errno, "UNKNOWN"), "error": str(exc)}


def receipt():
    return {"uid": os.geteuid(), "gid": os.getegid(), "kernel": list(os.uname()),
            "paths": {path: read_identity(path) for path in PATHS}}


def collect(evaluate):
    result = {"supervisor": receipt()}
    try:
        # Read trusted source before dropping privileges: /solution may not be
        # traversable by the worker. The child needs no access to that directory.
        source = Path(__file__).read_text()
        process = subprocess.run(["/usr/bin/python3", "-I", "-c", source],
            cwd="/", env=evaluate.child_environment(), preexec_fn=evaluate.child_limits,
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
        if process.returncode:
            result["worker"] = {"exit": process.returncode, "stderr": process.stderr[-4096:]}
        else:
            result["worker"] = json.loads(process.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        result["worker"] = {"error": str(exc)}
    return result


if __name__ == "__main__":
    json.dump(receipt(), sys.stdout)
    print()
