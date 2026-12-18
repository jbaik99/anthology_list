## Task and changes

TASK-192 optimizes complete GPU-to-host KV-cache page write-back, including layout conversion, across 24 workloads. Each call must preserve all copied bits, sources and unselected destination regions.

This revision fixes submission rejection based on documentation and unrelated files, removes plan selection and byte-at-a-time completion parsing from timing, replaces multi-GiB pipe transfers with bounded CPU shared-memory transport, and adds GPU-local placement attempts and diagnostics. Every warm-up and measured call still starts from non-answer destination contents and receives complete source/destination checks. Accepted timing and pristine references remain in a separate CPU supervisor. Both images pin the CUDA base digest; results record toolchain versions.

Author qualification compares 16 global launches, one/two-slot staging, geometry-specific combinations and a vectorized kernel, with fresh-output negative controls, contiguous D2H measurements and independent confirmation seeds. A second host reuses the first host's fixed plans. Ordinary baseline.sh still packages the supplied starter; author diagnostics run through a separate diagnostic package.

## Evidence and outstanding measurements

- Local: 49 CPU tests passed without skips; static checks passed 25 controls with one documented advisory and no failures. All 84 task files passed whitespace checks. The revised C++ worker cross-compiled for x86_64 and comparison kernels compiled to SM90 cubins. These are source/CPU checks, not hosted GPU execution or a Docker build.
- Historical official baseline for `90d24e0`: validation mean 0.000991294274914, sample std 0.0017169720494; test mean 0.00766599290104, sample std 0.010812216676; three runs per split. Bot commit `7829405` recorded these values. They do not qualify the revised runtime.
- Pending: hosted launch selection, sustained gains beyond the strong simple combination, distinct-host confirmation, timing-noise and full-validation-duration measurements, and a new official baseline after freezing the selected starter. The 1.20x target is not yet empirically qualified.

The public validator's required full reward.json mapping remains inspectable in its source; performance feedback omits reward. AUTHOR_NOTES documents this exposure explicitly for reviewer assessment. Original SGLang and UVM guard attribution is retained, with detailed author audits under solution/provenance.

This PR remains Draft pending the remaining GPU evidence and revised implementation QA. Target calibration, required agent trials, a valid reference solution and Final Sign-off remain subsequent stages.
