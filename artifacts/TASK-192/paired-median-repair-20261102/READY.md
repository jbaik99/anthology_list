# Baseline failure repair prepared for approval

Production HEAD remains af5b6ca2f. The official baseline remains failed: five
normal outcomes, Test 3 measurement_unstable. No new commit, push, GPU run, PR
edit, review command or platform submission has been performed.

The reviewable 16-file patch is `proposed-paired-median.patch`. It replaces the
two independently selected marginal Q25 latencies with the order-balanced
paired log-ratio median in both runtimes. The timing protocol, instructions,
contract and evidence reader are updated consistently. It retains the same
GPU kernel, plan, strong baseline, 24 equal weights, fifteen large cases,
every-call reset, full byte check, separate supervisor, wake, UVM guard,
completion barrier and fixed stability limits.

Verification completed: 88 relevant CPU tests passed; static 25 PASS and one
existing warning, zero blocking checks; patch application and whitespace
checks passed. No compilation of a different kernel or GPU execution was used.

The current failed 192-pair control has speedup 0.997410400 under the proposed
statistic. This is an offline replay, not a replacement official result. Earlier
8817 and 41001 sustained slow-mode failures remain refused. The replay also
rejects one older 41001 full control set that the old statistic had accepted;
that additional refusal is retained in `retained-replay.json`, not filtered.
The rule is applied uniformly and does not classify by source hash or outcome.

The remaining review process is unchanged: apply the approved source, commit
and push, pass automatic static/no-op checks, run the baseline once with both
environments and three trials, then request /review only after six normal
outcomes. The previous equivalent collection took about two hours. No new
/reference, profile switch, Probe ZIP or extra comparison is proposed.

PR_SENTENCE_CHANGE.txt specifies the single PR measurement sentence that must
match this source change. It contains no speculative result or progress report.
Both source publication and that sentence edit require explicit approval under
the user's instruction 8; the previous one-run authorization was already used.

The retained headroom and candidate-specific host findings keep their existing
evidence. This timing repair does not label those findings resolved. Complete
verification and an explicit disposition of each finding are still required
for the agreed human Check-in submission.
