## Experiments

The historical broad-workload screen measured 1.037460x for this global
page-owned streaming kernel, but did not independently confirm it. On the
revised factorial workload, the sole completed candidate validation
in request 40839787939 measured 1.009980x (invalid=0), below the 1.05 target.
The job was rejected because its preceding control script timed out. No hidden
replay completed. The entrypoint now only packages this fixed submission;
the pipeline performs validation. This is not a qualified final reference.

## Submitted solution

Each CTA reuses page mapping and destination bases, preloads eight independent
128-bit vectors, and writes in host layout order. One global 32x128 launch and
one kernel apply to every geometry and mapping, including the large regression
suite. Source, full-output checks and the complete-call clock are unchanged.
