# Paired latency statistic repair

This changes the timing statistic, not the GPU implementation, workload,
baseline strength, target or reward mapping. It addresses the identity-noise
finding in [review 4416472708](https://github.com/anthology-research/inference-optimization-1/pull/297#discussion_r4416472708).
That review was submitted on 2026-10-29 against 8c18d1e; it is not an approval
of this revision. The later Opus QA is a separate automated review.

## Why paired samples matter

The previous statistic independently selected each module's lower-quartile
latency within each execution order, then combined the two ratios. This can
lose the common host state that was present when each pair was measured.
The new statistic retains that pairing:

```
x_i = log(baseline_seconds_i) - log(submission_seconds_i)
m_0 = median(x_i for pairs starting with baseline)
m_1 = median(x_i for pairs starting with submission)
case_speedup = exp((m_0 + m_1) / 2)
```

A common pair-specific multiplicative host factor cancels within each ratio.
A constant multiplicative first-call penalty contributes opposite log offsets
to the two orders and cancels when they are averaged. Even-count medians are
taken in log space, so exchanging implementations reciprocates the statistic.
This does not assert cancellation of arbitrary candidate-specific host effects.

The same statistic applies to every performance case and every trusted identity
control, in both environments. Per-module latency diagnostics use order-specific
log-space median latencies; their ratio does not replace paired speedup.
No samples, cases, timings or valid historical zeros are removed.

## Retained protections and evidence boundaries

The 24 original equal weights, fifteen large cases, launch-tuned baseline and
optimized source/plan are unchanged. Every-call fresh destination contents,
full oracle checks, independent wake, CPU-owned timing, UVM protection, stream
completion barrier, Gen5 admission and fixed pair counts are unchanged.
The identity limits remain 1% per control and 0.3% in aggregate; sustained slow
modes retain the original 1.5x/20% refusal rule. The new timing protocol version
prevents an earlier result from qualifying this revision.

The failed af5b6ca2f Test 3 remains an official measurement failure. Its retained
192-pair trace is a CPU regression fixture, not a substitute for the unexecuted
cases. Earlier 8817 and 41001 sustained slow-mode traces must still fail. A new
fixture exercises correlated host states with exact identity, improvement and
regression factors; module exchange must also preserve reciprocity.

This repair does not establish additional optimization headroom, resolve the
candidate-specific admitted-host spread or claim automated QA approval. Those
findings retain their recorded evidence and require an explicit disposition in
review. There is no new vector/reference/profile experiment or changed scope.
