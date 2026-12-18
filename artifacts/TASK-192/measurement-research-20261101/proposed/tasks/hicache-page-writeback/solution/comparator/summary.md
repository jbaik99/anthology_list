## Experiments

Unmeasured author comparator, adapted from SGLang's staged relayout approach.
This plan uses two slots and eight pages per chunk (256 MiB at L=64, D=1024).
Measure one-slot and two-slot plans separately during hosted qualification.

## Submitted solution

Gather GPU layer tensors into packed page-first scratch. The trusted runtime
copies maximal contiguous destination runs and pipelines gather and D2H work.
Copy the three files to a temporary submission directory for author evaluation.
This comparator is not a calibrated reference solution.
