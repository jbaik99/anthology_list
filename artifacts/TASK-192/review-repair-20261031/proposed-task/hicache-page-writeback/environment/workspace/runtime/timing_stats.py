"""Fixed, order-balanced statistics over fully checked complete-call timings."""
import math
import statistics
import hashlib
import json
import ast


def trimmed_log_mean(ratios):
    """Trim one quarter from EACH tail, without selecting cases or retries."""
    if not ratios or any(not math.isfinite(r) or r <= 0 for r in ratios):
        raise ValueError("Positive finite ratios are required")
    ordered = sorted(math.log(r) for r in ratios)
    trim = len(ordered) // 4
    return statistics.mean(ordered[trim:len(ordered) - trim])


def summarize_pairs(pairs):
    by_order = {0: [], 1: []}
    for pair in pairs:
        order = pair["order"]
        if order not in ([0, 1], [1, 0], (0, 1), (1, 0)):
            raise ValueError("A pair must run each module exactly once")
        baseline, candidate = (pair["runs"][str(i)]["seconds"] for i in (0, 1))
        if any(not math.isfinite(t) or t <= 0 for t in (baseline, candidate)):
            raise ValueError("Invalid complete-call timing")
        by_order[order[0]].append(baseline / candidate)
    if not by_order[0] or len(by_order[0]) != len(by_order[1]):
        raise ValueError("Equal, nonzero pair counts per order are required")
    means = {str(i): trimmed_log_mean(values) for i, values in by_order.items()}
    return {
        "speedup": math.exp(statistics.mean(means.values())),
        "order_medians": {str(i): statistics.median(v) for i, v in by_order.items()},
        "order_log_means": means,
        "pairs_per_order": len(by_order[0]),
        "trimmed_per_tail_per_order": len(by_order[0]) // 4,
        "statistic": "equal-order 25%-trimmed mean of log baseline/candidate ratios",
    }


def paired_speedup(pairs):
    result = summarize_pairs(pairs)
    return result["speedup"], result["order_medians"]


def pair_count(settings, payload_bytes, regression=False):
    count = (settings["regression_pairs"] if regression else
             settings["small_pairs"] if payload_bytes <= settings["small_payload_bytes"] else
             settings["pairs"])
    if type(count) is not int or count <= 0 or count % 2:
        raise ValueError("The timed pair count must be a positive even integer")
    return count


def protocol_receipt(runtime, settings):
    """Bind comparisons to the same wake, worker, estimator and sample counts."""
    supervisor = ast.parse((runtime / "evaluate.py").read_text())
    timed_worker = next(node for node in supervisor.body
                        if isinstance(node, ast.ClassDef) and node.name == "Worker")
    receipt = {
        "version": "trusted-identity-guard-v2",
        "settings": settings,
        "source_sha256": {name: hashlib.sha256((runtime / name).read_bytes()).hexdigest()
                          for name in ("worker.cpp", "wake.cu", "timing_stats.py", "fixtures.py", "stability.py")},
        # Both images share this entire supervisor class. Their intentional
        # link-admission difference is outside it and before any timed call.
        "supervisor_worker_sha256": hashlib.sha256(
            ast.dump(timed_worker, include_attributes=False).encode()).hexdigest(),
    }
    class NormalizeLinkAdmission(ast.NodeTransformer):
        # The development image warns on a different PCIe link; the protected
        # image refuses it. Bind all other supervisor logic to the receipt.
        def visit_Expr(self, node):
            if (isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name)
                    and node.value.func.id == "require_gen5_x16"):
                return None
            return self.generic_visit(node)

        def visit_Try(self, node):
            if (len(node.body) == 1 and isinstance(node.body[0], ast.Expr)
                    and isinstance(node.body[0].value, ast.Call)
                    and isinstance(node.body[0].value.func, ast.Name)
                    and node.body[0].value.func.id == "require_gen5_x16"):
                return None
            return self.generic_visit(node)

    normalized = NormalizeLinkAdmission().visit(supervisor)
    receipt["supervisor_sha256"] = hashlib.sha256(
        ast.dump(normalized, include_attributes=False).encode()).hexdigest()
    receipt["sha256"] = hashlib.sha256(json.dumps(receipt, sort_keys=True).encode()).hexdigest()
    return receipt
