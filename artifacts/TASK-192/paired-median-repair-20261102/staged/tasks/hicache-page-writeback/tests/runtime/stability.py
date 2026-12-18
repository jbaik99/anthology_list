"""Fixed checks on trusted baseline-only controls, independent of submissions."""
import math
import statistics

CONTROL_PAIRS = 12
CONTROL_WARMUPS = 2
MAX_CASE_DEVIATION = .01
MAX_AGGREGATE_DEVIATION = .003
SLOW_FACTOR = 1.5
MAX_SLOW_FRACTION = .20


def summarize_identity(pairs, expected_pairs=CONTROL_PAIRS):
    from timing_stats import summarize_pairs
    if type(expected_pairs) is not int or expected_pairs <= 0 or expected_pairs % 2:
        raise ValueError("Trusted identity requires a fixed positive even pair count")
    if len(pairs) != expected_pairs:
        raise ValueError("Incomplete trusted identity control")
    summary = summarize_pairs(pairs)
    ratios = [math.log(p["runs"]["0"]["seconds"] / p["runs"]["1"]["seconds"])
              for p in pairs]
    quartiles = statistics.quantiles(ratios, n=4, method="inclusive")
    slow = {}
    for module in ("0", "1"):
        values = [p["runs"][module]["seconds"] for p in pairs]
        minimum = min(values)
        slow[module] = sum(value > SLOW_FACTOR * minimum for value in values) / len(values)
    reasons = []
    if abs(summary["speedup"] - 1) > MAX_CASE_DEVIATION:
        reasons.append("trusted identity differs from unity by more than 1%")
    if any(fraction > MAX_SLOW_FRACTION for fraction in slow.values()):
        reasons.append("trusted baseline latency has a sustained second mode")
    return {"passed": not reasons, "reasons": reasons,
            "speedup": summary["speedup"], "order_medians": summary["order_medians"],
            # Per-call IQR is diagnostic: it mixes order effects and individual
            # call jitter, not uncertainty of the balanced latency statistic.
            "log_iqr": quartiles[2] - quartiles[0], "slow_fraction": slow,
            "thresholds": {"case_deviation": MAX_CASE_DEVIATION,
                "aggregate_deviation": MAX_AGGREGATE_DEVIATION,
                "slow_factor": SLOW_FACTOR,
                "slow_fraction": MAX_SLOW_FRACTION}}


def summarize_controls(controls):
    if not controls or any(not c["summary"]["passed"] for c in controls):
        return {"passed": False, "reason": "missing or failed trusted identity control"}
    speedup = math.exp(statistics.mean(math.log(c["summary"]["speedup"]) for c in controls))
    return {"passed": abs(speedup - 1) <= MAX_AGGREGATE_DEVIATION,
            "speedup": speedup, "signed_deviation": speedup - 1,
            "threshold": MAX_AGGREGATE_DEVIATION}
