Hi Niyati, I've pushed [1003c6d40](https://github.com/anthology-research/inference-optimization-1/commit/1003c6d40ea0e41166c38436d7e160dfddfda2bd). Both push checks pass, and the no-op correctly rejects an empty submission with invalid=1 and reward=0.

This fixes the stale metric and baseline descriptions, aligns the Gen4 documentation with the code, and removes the proposal-review framing. The original 24 equally weighted cases, all fifteen large transfers and strong starter are preserved. The supervisor-owned timing, full per-call oracle and memory protections you previously accepted are unchanged.

For the reward-output Minor, the required numeric fields are retained because the repository's validation contract checks both entrypoints for them. Removing the schema declaration fails that check. I propose treating this as a documented contract-based justification; normal feedback continues to show engineering metrics.

On headroom, my recommendation is to retain the approved workload and strong starter. Please give a decision on whether that original transfer-heavy workload is acceptable for the task. If this needs an admin ruling, could you route that specific decision as you did for PR #327? I'd like to settle it before another paid measurement cycle.

The candidate-host consistency comparison remains the separate verification required by your review. This documentation commit and its push checks are not being presented as candidate-performance evidence.
