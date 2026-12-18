"""CPU-only timing diagnostics. No observation affects acceptance or scoring.

The worker scheduling window includes ARM/wake and the timed call. Supervisor
CPU counters bracket only the timed call. Neither is a GPU execution timer.
Unsupported procfs counters are recorded as unavailable, without host refusal.
"""
from pathlib import Path
import resource


def worker_schedule(pid):
    if type(pid) is not int or pid <= 0:
        return {"available": False, "reason": "worker pid unavailable"}
    try:
        fields = (Path("/proc") / str(pid) / "schedstat").read_text().split()
        if len(fields) != 3:
            raise ValueError("schedstat requires three counters")
        run, wait, slices = map(int, fields)
        if min(run, wait, slices) < 0:
            raise ValueError("negative scheduler counter")
        return {"available": any((run, wait, slices)), "running_ns": run,
                "waiting_ns": wait, "timeslices": slices}
    except (OSError, ValueError) as exc:
        return {"available": False, "reason": type(exc).__name__}


def supervisor_usage():
    try:
        value = resource.getrusage(resource.RUSAGE_THREAD)
        return {"available": True, "cpu_seconds": value.ru_utime + value.ru_stime,
                "voluntary_switches": value.ru_nvcsw,
                "involuntary_switches": value.ru_nivcsw}
    except (AttributeError, OSError, ValueError) as exc:
        return {"available": False, "reason": type(exc).__name__}


def counter_difference(before, after, keys):
    result = {key: after[key] - before[key] for key in keys}
    if any(value < 0 for value in result.values()):
        return {"available": False, "reason": "scheduler counter decreased"}
    return {"available": True, **result}


class TimingObservation:
    def __init__(self, worker_pid):
        self.worker_pid = worker_pid
        self.worker_before = worker_schedule(worker_pid)

    def before_clock(self):
        self.supervisor_before = supervisor_usage()

    def finish(self, elapsed):
        # Read CPU counters after the authoritative external wall clock stops.
        supervisor_after = supervisor_usage()
        worker_after = worker_schedule(self.worker_pid)
        supervisor = ({"available": False, "reason": "thread usage unavailable"}
            if not self.supervisor_before.get("available", True) or not supervisor_after.get("available", True) else
            counter_difference(self.supervisor_before, supervisor_after,
                ("cpu_seconds", "voluntary_switches", "involuntary_switches")))
        worker = ({"available": False, "reason": "worker schedstat unavailable"}
            if not self.worker_before["available"] or not worker_after["available"] else
            counter_difference(self.worker_before, worker_after,
                ("running_ns", "waiting_ns", "timeslices")))
        return {"score_source": "external_supervisor_wall_clock",
                "external_seconds": elapsed,
                "supervisor_timed_call": supervisor,
                "worker_arm_and_call": worker,
                "worker_window_includes_arm": True}
