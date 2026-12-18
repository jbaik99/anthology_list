"""Fixed, order-balanced statistics over fully checked complete-call timings."""
import math
import statistics
import hashlib
import json
import ast

PROTOCOL_VERSION = "trusted-order-paired-median-pinned-v13"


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
    # Work on the paired log ratio before combining execution orders. This
    # preserves each pair's shared host state and treats module exchange
    # reciprocally, including even sample counts. A constant multiplicative
    # first-call penalty cancels between the two balanced execution orders.
    log_medians = {str(order): statistics.median(math.log(r) for r in ratios)
                   for order, ratios in by_order.items()}
    order_medians = {order: math.exp(value) for order, value in log_medians.items()}
    order_latencies = {str(order): {
        key: math.exp(statistics.median(math.log(value) for value in values))
        for key, values in modules.items()} for order, modules in ordered_latencies.items()}
    latencies = {key: math.sqrt(order_latencies['0'][key] * order_latencies['1'][key])
                 for key in ('0', '1')}
    return {
        "speedup": math.exp(statistics.mean(log_medians.values())),
        "order_medians": order_medians,
        "paired_log_medians": log_medians,
        "pairs_per_order": len(by_order[0]),
        "latency_quantile": .5,
        "latency_seconds": latencies,
        "order_quantiles": order_latencies,
        "statistic": "geometric mean of order-specific paired log-ratio medians",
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
        "version": PROTOCOL_VERSION,
        "settings": settings,
        "source_sha256": {name: hashlib.sha256((runtime / name).read_bytes()).hexdigest()
                          for name in ("worker.cpp", "wake.cu", "timing_stats.py", "timing_order.py", "fixtures.py", "stability.py", "cpu_bulk.py", "transport.py", "bytecheck.py", "cpu_placement.py", "completion.h", "native_io.cpp", "native_io.py", "active_link.h", "placement.h", "mapped_host.h")},
        # Bind the complete CPU request/response path. Hardware admission
        # happens before submitted compilation and timed execution.
        "supervisor_worker_sha256": hashlib.sha256(
            ast.dump(timed_worker, include_attributes=False).encode()).hexdigest(),
    }
    class NormalizeLinkAdmission(ast.NodeTransformer):
        # Bind all execution logic; keep the pre-test link check separate.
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
