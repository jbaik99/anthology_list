## Submitted solution

Assemble 32 KiB tiles in final host-row order, then emit one bulk host store.
Wait for its shared-source read before reusing the single buffer, allowing
previous host writes to continue. A full bulk wait at exit and the runtime's
context synchronization complete every destination byte. Narrow source operands
use warp asynchronous gathers; wider operands use bulk input and a transaction
barrier. Source and destination mappings are read from this request.

Combine tokens only across the entire layer dimension within one mapped page.
Otherwise combine adjacent layers of one token. Every original performance
geometry uses this path under every mapping. Generic dimensions retain the
existing host-row implementation; no request uses the baseline as a fallback.
The fixed plan is 256 x 32 with no shape rules. One 32 KiB tile and its barrier
use 32,784 bytes of static shared memory. The original baseline and the equal
weights of all 24 cases are preserved. The 1.05x engineering target is unchanged
from the preceding local proposal; it is not a measured gain.

## Experiments

Relative to the preceding local producer, output operation counts halve on
21 cases and fall to one quarter on the three wide-input cases. These are
operation counts, not GPU speedups. CPU byte/ownership models and native SM90
compilation are local checks, separate from device correctness and throughput.
No new GPU result is claimed for this source.

Published 1ff00883 completed four evaluations at geometric-mean speedup
1.0272552261x, then validation 3 stopped in a trusted identity control and test
3 did not start. The collection failed. It does not measure this source or its
current timing protocol. The measured 52e84ae9 source is preserved separately.
See `TMA_NOTES.md` for design sources, synchronization and tradeoffs, and
`../REFERENCE_RESULTS.md` for the unmodified historical measurements.
