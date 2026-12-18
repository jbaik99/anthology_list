<!-- qa-review:claude-code:claude-opus-5-5 -->

### 🧪 Implementation QA · Opus 5.5 · high

#### Since last review

**Fixed (0)**

**Still open (4)**

1. <details><summary>🔴 <b>Headroom still about 2–3% against a 1.05x anchor; no measurement under the current protocol separates real solutions from vectorization or launch tuning</b> · <code>tests/runtime/fixtures.py:12-15</code> · Still open</summary>

   **Checks:** Leave meaningful headroom over baseline; Make the optimization the challenge; Avoid contrived gate-based difficulty; Reward only genuine metric gains

   The primary metric is an equal-weight geomean over 24 cases. Fifteen of them (62.5% of the weight) are 128 MiB–1 GiB transfers that the starter already runs near the Gen5 x16 link rate. HEAD baseline payload averages 45.9–46.9 GB/s, and the large cases sit around 48–50 GB/s. The small cases are bounded by fixed dispatch and sync overhead.

   The most recent measurement of the author's best design is the cooperative SM-output reference at 07b4522 (collection 41347146352). It scored:
   - 1.02188x (reward 0.44);
   - 1.02526x (0.51);
   - 1.03293x (0.66).
   Earlier designs are in the same 1.01–1.03x band: page-fused TMA, bulk host rows, single-buffer TMA output, and the d91561e SM-output source.

   Since the previous review, the commits changed only the timing protocol: the completion poll, native I/O, link refresh and the v12 paired median. The author states plainly that 'This repair does not establish additional optimization headroom' and 'There is no new vector/reference/profile experiment'. Neither the reference nor a fixed-vector or launch-tuned control has been measured under v12. So it is still unknown how much of the roughly 3% a trivial vector widening or a blocks/threads sweep already captures.

   With honest solutions spanning roughly 2–3% of latency, moving from reward 0.4 to 0.7 or from 0.7 to 1.0 means finding only about 1.5% more aggregate latency. The cross-host spread of a single submission (next finding) is similar in size. Reviewer 2's blocker therefore stands: 'it is not yet shown that a defensible higher anchor exists with real separation between vectorization and a genuine solution above cross-host noise'.

   The low baseline noise at HEAD is a real improvement, but it does not create headroom.

   **Evidence:** Executed (parsed retained artifacts):
   - .qa-evidence/runs/41347146352/artifacts/13099782816/files/run-*/**/verifier/reward.json: validation-2 1.02188 (pci 0000:5d:00.0), validation-3 1.02526 (0000:06:00.0), test-3 1.03293 (0000:db:00.0). PCI comes from the PLACEMENT line in worker-64-1024.log.
   - HEAD baseline 41498073106 (artifact 13168160833) reward.json: speedup 0.99984–1.00076, payload_gbps 45.87–46.89.

   Static:
   - solution/PAIRED_MEDIAN_REPAIR.md, final paragraph: 'does not establish additional optimization headroom … There is no new vector/reference/profile experiment'.
   - solution/REFERENCE_RESULTS.md: 'The same-protocol fixed-vector/launch-control separation required by the human review is still absent'; also 'did not enlarge the measured 2.19--3.29 percent optimization range'.
   - tests/runtime/fixtures.py:12-15 (GEOMETRIES, 24 equal-weight cases, REGRESSION_GEOMETRIES empty).
   - instruction.md Success Criteria: 1.05x target.
   - thread.md M2: Reviewer 2's headroom blocker.

   **Fix:** 1. Under the current v12 protocol, measure all 24 cases on at least three Gen5 hosts of one admitted class for each of:
      - identity;
      - a launch-only tuned starter (blocks/threads sweep);
      - the fixed direct_vector control;
      - the HEAD reference.
      Retain details.json. Show that the reference-minus-vector gap is several multiples of the cross-host spread.
   2. If the gap is small, widen the optimization range. Either re-weight the primary metric toward cases where layout conversion, launch and descriptor overhead dominate (for example 1–16 pages across several L/D), or move most link-bound 128 MiB–1 GiB transfers to correctness checks plus a stated-tolerance regression guard. Alternatively, obtain explicit reviewer sign-off that a roughly 3% equal-weight range is acceptable.
   3. Derive the anchor from a measured ceiling: trusted empty-call latency plus the best contiguous D2H rate per case. Update instruction.md and REFERENCE_RESULTS.md accordingly. Lower the anchor only after (1) shows separation.

   </details>

2. <details><summary>🔴 <b>The same submission&#x27;s reward depends on which admitted Gen5 host it lands on: the 07b4522 reference spans 1.022–1.033x (reward 0.44–0.66), and the 00:09.0 regression class was never re-measured</b> · <code>tests/runtime/evaluate.py:55-83</code> · Still open</summary>

   **Checks:** Produce stable results across repetitions; Measure the intended objective accurately; Support the intended execution environments; Test the intended generalization shift

   Admission still checks only that the GPU reports a 32 GT/s x16 link, now refreshed after trusted traffic, plus the memory guard. The stability guard compares the trusted baseline against itself, so it cannot detect host effects that act only on the candidate's mapped-host write path.

   The latest reference measurement (07b4522, three Gen5 hosts with different PCI and NUMA classes: 5d/numa 0, 06/numa -1, db/numa 1) gives 1.0219, 1.0253 and 1.0329x. That is a 0.22 reward spread for one unchanged source. Earlier, the af936cb reference scored 0.911x on a 0000:00:09.0 host, with all 24 cases regressed and identity controls at 0.99993x. That is a systematic candidate-path effect on an admitted host class. The class is still admitted: HEAD baseline test-3 ran on 0000:00:09.0.

   The author's PAIRED_MEDIAN_REPAIR.md states that the change 'does not … resolve the candidate-specific admitted-host spread'. With honest gains of only about 2–3% (previous finding), the host draw decides a large share of the hidden reward, and an agent's validation host can rank designs differently from its hidden host.

   **Evidence:** Executed:
   - 41347146352 reward.json and PLACEMENT receipts: 1.02188 on 0000:5d:00.0 (numa 0), 1.02526 on 0000:06:00.0 (numa -1), 1.03293 on 0000:db:00.0 (numa 1).
   - HEAD baseline 41498073106 test-3 PLACEMENT_COLD: pci 0000:00:09.0, gpu_numa_node -1, 32 GT/s x16. That run was admitted and valid.

   Static:
   - tests/runtime/evaluate.py:55-83 (require_gen5_x16 checks only speed, width, refresh label and a single PCI address).
   - solution/REFERENCE_RESULTS.md 'Completed af936cb collection': Test 3 0.9110760552x, all 24 cases regressed.
   - solution/PAIRED_MEDIAN_REPAIR.md final paragraph.

   **Fix:** 1. Run the HEAD reference and a fixed vector control on at least two 00:09.0/numa -1 class hosts and two bare-metal-class hosts under v12. Retain details.json.
   2. If candidate-path ratios still differ by more than about 1% across admitted classes, do one of the following:
      a. Restrict admission, in both evaluators, to one measured host class using a trusted fingerprint already in the PLACEMENT receipts (gpu_numa_node, PCI topology or a virtualization marker). Route an off-class host to environment_unsupported.json before any test.
      b. Add a trusted mapped-host vector-store probe to admission and refuse hosts whose ratio to trusted D2H falls outside a recorded band.
      c. Change the destination allocation or registration so mapped-host write behaviour is uniform, and show that the reference agrees within about 1% across classes.
   3. Report paired per-host-class results in REFERENCE_RESULTS.md, and state the admitted host class in instruction.md next to the Gen5 x16 requirement.

   </details>

3. <details><summary>🟡 <b>Agent image still installs the 1.05x reward clip, val.sh documents a &#x27;reward&#x27; field, and the agent-visible runtime carries hash-bucket split machinery and &#x27;approved proposal&#x27; framing</b> · <code>environment/Dockerfile:12-13</code> · Still open</summary>

   **Checks:** Explain tools without prescribing solutions; Align validation and grading interfaces; Find disclosures in agent workspaces

   This is unchanged since the previous review.

   First, environment/Dockerfile copies trusted/result_writer.py world-readable to /opt/hicache/result_writer.py. The file contains TARGET_SPEEDUP = 1.05 and max(0, min(1, (speedup-1)/(TARGET-1))). That gives the agent the exact reward map and tells it that gains beyond 1.05x earn nothing.

   Second, a full val.sh run passes its result through that writer and stores the output, including 'reward', in /logs/verifier/reward.json. val.sh's header documents '{"reward": float, ...}'. Stdout strips the field via performance_feedback(), but the agent-readable file and the header still expose reward bookkeeping.

   Third, the agent-visible fixtures.py and suite.json still show that the held-out evaluation uses the other parity of a SHA-256 mapping bucket (mapping_bucket: 0 versus 1). CONTRACT.md and fixtures.py also refer to 'the approved proposal'.

   Impact is limited. The instruction already states the 1.05x target, and plans cannot see mappings, so no answers leak.

   **Evidence:** Static:
   - environment/Dockerfile:12-13 (COPY trusted/result_writer.py; chmod 444).
   - environment/trusted/result_writer.py:6,16-17.
   - environment/workspace/validation/val.sh:3-4.
   - environment/workspace/runtime/evaluate.py:896-910 (full mode writes the writer output, with reward, to reward.json).
   - environment/workspace/runtime/suite.json:1.
   - environment/workspace/runtime/fixtures.py:48-90.
   - environment/workspace/runtime/CONTRACT.md:131 ('approved proposal's 24 performance workloads').
   - environment/workspace/runtime/fixtures.py:11 ('Approved proposal, section 04').

   **Fix:** 1. Do not install result_writer.py in the agent image. In environment/workspace/runtime/evaluate.py, have full mode write only invalid, speedup, latency_ms and payload_gbps, for example to validation.json. Keep the clipped mapping only in tests/trusted/result_writer.py and tests/runtime/evaluate.py.
   2. Remove 'reward' from val.sh's header.
   3. Replace the agent-side bucket mechanism with a neutral description ('validation and evaluation draw disjoint page mappings from the same distribution'), keeping the hidden bucket unchanged. Drop the 'approved proposal' references from agent-visible files.

   </details>

4. <details><summary>🟡 <b>Agent sessions on Gen4 hosts now get no validation timing at all: validation refuses non-Gen5 links, and the healthcheck does not replace the host</b> · <code>environment/workspace/runtime/evaluate.py:114</code> · Still open</summary>

   **Checks:** Support the intended execution environments; Verify baseline validity and consistency; Set appropriate consistent resource budgets

   8817daa moved the Gen5 x16 gate into the shared evaluate.py, so agent-side validation now refuses a Gen4 host. That covers quick and full validation, because preflight_memory runs in both. Before this change, validation only warned. The startup healthcheck (setup_check.py) checks only that files exist. The link healthcheck tried in 07b4522 was removed because it ended trials instead of replacing the host.

   The agent environment still lands on 16 GT/s hosts. Collection 41435375440 refused validation-3 and test-2 on '16.0 GT/s PCIe' x16. Earlier evidence showed about 10% of validation-side evaluations on Gen4.

   An agent placed on such a host therefore has no supplied timing feedback for the whole session. It can only write its own microbenchmarks on a link class the hidden evaluator refuses. instruction.md discloses this, so the agent is not misled, but those rollouts are not representative of the task.

   Separately, measurement_unstable still ends about 1 in 10 recent evaluations after up to an hour (41377432464 test-3, 41404726066 test-1, 41470129021 test-3; 0 of 6 at HEAD). That costs agent session time but correctly produces no reward.

   **Evidence:** Executed:
   - 41435375440 environment_unsupported.json for validation-3 and test-2: 'GPU PCIe Gen5 x16 required; mapped observed '16.0 GT/s PCIe' x16'.
   - measurement_unstable.json in 41377432464 test-3, 41404726066 test-1 and 41470129021 test-3.

   Static:
   - environment/workspace/runtime/evaluate.py:114 (require_gen5_x16 is called for both modes; the file is identical to tests/runtime/evaluate.py).
   - environment/workspace/runtime/setup_check.py:13-19 (no link check).
   - instruction.md:48-50.
   - solution/REFERENCE_RESULTS.md 'Historical admission repair' (the healthcheck ended Validation 1 and Test 2).

   **Fix:** Work with operators to make the agent sandbox's host class match hidden admission. One option is a provider-side GPU/host selector. Another is a healthcheck failure mode that Harbor treats as sandbox replacement rather than trial failure; test that behaviour explicitly. If neither is feasible, record which rollouts landed on non-Gen5 hosts and exclude or rerun them in calibration, and state that policy in the PR.

   </details>

5. <details><summary>🟡 <b>Stale or contradictory records: task.toml metrics say 25th percentile but the code uses medians, task.toml calls measured stats &#x27;zero placeholders&#x27;, and agent CONTRACT.md says a non-Gen5 link only warns</b> · <code>task.toml:18-21</code> · New</summary>

   **Checks:** Keep metadata consistent with implementation; Structure instructions as engineering tickets; Keep paths and commands accurate

   Three records disagree with the current code.

   First, d396401 switched the statistic to order-specific paired log-ratio medians (timing_stats.py summarize_pairs, latency_quantile .5), and instruction.md describes medians. All three [[metadata.metrics]] descriptions in task.toml still say '25th-percentile'.

   Second, the task.toml comment above baseline_validation and baseline_test says they are 'zero placeholders' describing the af936cb evaluator. They are in fact the HEAD measured values (0.00898/0.00799 and 0.00309/0.00505). Reviewer 2 already listed this contradiction.

   Third, the agent-visible CONTRACT.md:127-129 says 'On a different or unverifiable link, local validation records a warning and continues'. The shared evaluate.py now raises EnvironmentUnsupported, and instruction.md says validation 'produces no performance result'. An agent reading the contract would expect usable timings on Gen4.

   **Evidence:** Static:
   - task.toml:18-21 (PROVISIONAL / zero placeholders comment) and task.toml:22-23 (measured values).
   - task.toml:27, 32, 37 ('25th-percentile').
   - tests/runtime/timing_stats.py:18-62 (median statistic).
   - environment/workspace/runtime/CONTRACT.md:127-129 versus environment/workspace/runtime/evaluate.py:55-83, 114 and instruction.md:48-50.
   - Executed: diff -r environment/workspace/runtime tests/runtime shows only CONTRACT.md and suite.json differ.

   **Fix:** 1. Update the three metric descriptions in task.toml to 'geometric mean over 24 cases of the average of order-specific median paired log ratios' (and medians for latency_ms and payload_gbps).
   2. Replace the stale task.toml comment with one stating that the values are the HEAD baseline measurements from collection 41498073106.
   3. Rewrite agent CONTRACT.md:127-129 to match the code: a non-Gen5-x16 link is refused before any submission test and produces no performance result.

   </details>

<details><summary>Run details</summary>

| | |
|---|---|
| Harness | `claude-code` |
| Model | `claude-opus-5-5` |
| Effort | `high` |
| Prompt | `inference-optimization-implementation-qa` |
| Head commit | [`f80c096`](https://github.com/anthology-research/inference-optimization-1/commit/f80c096bc0c49bd0d75fb7cbdc232286142ddd7d) |
| Duration | 6m 30s |
| Turns | 32 |
| Tokens | 2,570,629 in (2,406,214 cached) · 139,569 cache write · 28,178 out |
| Cost | $1.8500 |
| Workflow run | [Open run](https://github.com/anthology-research/inference-optimization-1/actions/runs/41535801850) |
| Artifacts | [Browse downloads](https://github.com/anthology-research/inference-optimization-1/actions/runs/41535801850#artifacts) |

Open the run's **Artifacts** section to download the review outputs and any input evidence uploaded by the calling workflow. Downloads require repository access and remain available until they expire.


</details>

