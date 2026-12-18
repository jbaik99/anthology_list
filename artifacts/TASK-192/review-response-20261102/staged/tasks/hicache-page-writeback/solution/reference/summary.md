## Submitted solution

Use the existing cooperative tile ownership and per-request cached layer/page
addresses. For widths through 1024, each thread keeps two private input tiles
and drains its own vectors with the existing coalesced SM host-store operation.
This removes the shared-memory round trip and cp.async group waits from that
path. Width 2048 retains the existing cross-thread bulk-input implementation,
including both CTA barriers. The plan selects only by public input width; all
requests use 256 blocks and 128 threads. It never selects by mapping, host,
measurements or expected answers. All original 24 performance cases, including
all 15 large cases, retain their equal weights and complete-call checks.

## Experiments

This source has CPU full-payload checks for all 24 proposal cases, plus generic,
empty, repeated-source, permuted/scattered, full-pool and fallback cases: 49
scenarios. Native CPU tests are not CUDA/PTX execution or GPU performance.
SM90 compilation reports 121 registers, zero shared memory and zero spills for
the private entry. The old bulk entry and unchanged starter retain identical
machine-code sections. The private entry's register use is higher than the old
entry's 56; no GPU gain or cross-host stability is inferred from compilation.

The prior 07b45221b reference had three completed Gen5 measurements of
1.021875x--1.032929x and three missing results. They do not measure this source.
The subsequent 8817daae2 baseline completed five evaluations and stopped Test 3
on a trusted baseline-only second latency mode. These records are retained;
none is converted to a successful collection. This candidate has no hosted
measurement. No target, reward function or baseline was changed.
