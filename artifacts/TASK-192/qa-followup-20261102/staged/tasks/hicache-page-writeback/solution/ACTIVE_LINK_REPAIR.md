# Refresh PCIe admission after trusted traffic

Baseline 41435375440 on 33ad763cf completed validation 1, test 1 and
validation 2. All three completed the original 24 performance cases, four
correctness cases and 14 trusted stability controls. Their speedups were
0.9998848813, 1.0009444979 and 1.0005813068. These are identity results,
not measurements of the optimized reference.

Test 2 and validation 3 were refused before testing. Both final receipts
reported current 16 GT/s x16 and maximum 32 GT/s x16. Their job logs show
three automatic retries, also refused. Test 3 did not start after validation
3 failed. The collection remains incomplete; missing results are not zeroes.

## Defect and change

Policy previously read current_link_speed in its constructor before CUDA
context creation. That cached value was printed and used for admission
without a refresh. NVIDIA documents that current PCIe generation/width may
be reduced while a GPU is idle. The retained receipts therefore do not
establish that these hosts are permanently limited to Gen4.

After context creation and UVM verification, trusted code now performs two
fixed batches of eight 64 MiB D2H copies on private buffers. The first batch
completes before the second is queued. Current and maximum link properties
are reread while the second batch is queued; that batch is drained before
the buffers are released. Cold and refreshed receipts are separately named.
No submitted module, request input, oracle, timer or performance ratio is
used by this activation step.

Both evaluators require the refreshed observation and actual 32 GT/s x16.
A host still reporting 16 GT/s, x8, missing properties or only maximum
Gen5 capability remains unsupported. Admission happens before submitted
compilation/testing. CUDA/transfer errors remain explicit errors.

Protocol v11 also binds placement.h and active_link.h. Earlier v10 outcomes
are historical evidence and cannot be combined with v11 qualification.
The GPU starter/reference sources and plans, 24 equal weights, 15 large
cases, all correctness checks and timing/stability limits are unchanged.

The candidate-specific host-variation and narrow-headroom dispositions in
NATIVE_TRANSPORT_REPAIR.md still apply. This change repairs link observation;
it does not add host-class filtering, reward changes or new reference claims.
The agreed path remains required successful validation, current QA with a
response to every finding, and honest disclosure for human Check-in review.

## Reference

NVIDIA System Management Interface, GPU Link information, Current and Max:
https://docs.nvidia.com/deploy/nvidia-smi/
