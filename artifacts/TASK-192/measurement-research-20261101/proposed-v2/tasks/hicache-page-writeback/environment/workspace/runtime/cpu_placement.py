"""Choose separate allowed CPU cores for the supervisor and CUDA worker."""
from pathlib import Path


def core_key(cpu):
    root = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology")
    try:
        return ((root / "physical_package_id").read_text().strip(),
                (root / "core_id").read_text().strip())
    except OSError:
        return ("unavailable", cpu)


def choose(supervisor, worker):
    available = sorted(set(supervisor) & set(worker))
    if len(available) < 2:
        raise ValueError("Timing requires two allowed CPU threads")
    first = available[0]
    second = next((cpu for cpu in available[1:] if core_key(cpu) != core_key(first)), available[1])
    return first, second
