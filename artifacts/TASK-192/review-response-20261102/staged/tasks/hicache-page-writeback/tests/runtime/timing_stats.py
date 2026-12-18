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
    ordered_latencies = {i: {"0": [], "1": []} for i in (0, 1)}
    for pair in pairs:
        order = pair["order"]
        if order not in ([0, 1], [1, 0], (0, 1), (1, 0)):
            raise ValueError("A pair must run each module exactly once")
        baseline, candidate = (pair["runs"][str(i)]["seconds"] for i in (0, 1))
        if any(not math.isfinite(t) or t <= 0 for t in (baseline, candidate)):
            raise ValueError("Invalid complete-call timing")
        by_order[order[0]].append(baseline / candidate)
        ordered_latencies[order[0]]["0"].append(baseline)
        ordered_latencies[order[0]]["1"].append(candidate)
    if not by_order[0] or len(by_order[0]) != len(by_order[1]):
        raise ValueError("Equal, nonzero pair counts per order are required")
    # Stratify BEFORE taking quantiles: pooling can compare a fast-state
    # baseline from one order with a candidate from a different host state.
    # A common multiplicative first-call penalty cancels exactly in the
    # geometric mean of the two order-specific ratios, regardless of the
    # latency distribution in each order. Every sample remains in the report.
    order_quantiles = {str(order): {
        key: (values[0] if len(values) == 1 else
              statistics.quantiles(values, n=4, method="inclusive")[0])
        for key, values in modules.items()} for order, modules in ordered_latencies.items()}
    quartiles = {key: math.sqrt(order_quantiles['0'][key] * order_quantiles['1'][key])
                 for key in ('0', '1')}
    return {
        "speedup": quartiles["0"] / quartiles["1"],
        "order_medians": {str(i): statistics.median(v) for i, v in by_order.items()},
        "pairs_per_order": len(by_order[0]),
        "latency_quantile": .25,
        "latency_seconds": quartiles,
        "order_quantiles": order_quantiles,
        "statistic": "geometric mean of order-specific 25th-percentile complete-call latency ratios",
    }


def paired_speedup(pairs):
    result = summarize_pairs(pairs)
    return result["speedup"], result["order_medians"]


def pair_count(settings, payload_bytes, regression=False):
    count = (settings["regression_pairs"] if regression else
             settings["small_pairs"] if payload_bytes <= settings["small_payload_bytes"] else
             settings["medium_pairs"] if payload_bytes <= settings["medium_payload_bytes"] else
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
        "version": "trusted-order-quantile-v9-cpu-observation",
        "settings": settings,
        "source_sha256": {name: hashlib.sha256((runtime / name).read_bytes()).hexdigest()
                          for name in ("worker.cpp", "wake.cu", "timing_stats.py", "timing_order.py", "fixtures.py", "stability.py", "cpu_bulk.py", "transport.py", "bytecheck.py", "cpu_placement.py", "timing_diagnostics.py")},
        # Both images share this entire supervisor class. Their intentional
        # link-admission difference is outside it and before any timed call.
        "supervisor_worker_sha256": hashlib.sha256(
            ast.dump(timed_worker, include_attributes=False).encode()).hexdigest(),
    }
    class NormalizeLinkAdmission(ast.NodeTransformer):
        # Link-admission policy may warn or require a matching PCIe link. Bind all other supervisor logic to the receipt.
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
