## Experiments

The historical broad-workload screen measured 1.037460x for this global
page-owned streaming kernel, but did not independently confirm it. The revised
factorial workload and first-touch allocation have no hosted result yet.
The reference command records identity and simple controls before the pipeline
evaluates this fixed submission. It never chooses a plan using those results.

## Submitted solution

Each CTA reuses page mapping and destination bases, preloads eight independent
128-bit vectors, and writes in host layout order. One global 32x128 launch and
one kernel apply to every geometry and mapping, including the large regression
suite. Source, full-output checks and the complete-call clock are unchanged.
