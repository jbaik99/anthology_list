# QA Minor 3: required result interface and limited disclosure

The deployed contribution check at release
`526d0e871b5cb2d2e35612f71123754c50f134ef` requires both validation/val.sh and
tests/test.sh to write `/logs/verifier/reward.json` with numeric `reward`,
`invalid` and every declared metric. The current implementation guide §3.3
also requires equivalent submission checks, correctness criteria, metrics and
scoring rules in development validation and the verifier.

Sources:

- https://github.com/anthology-research/inference-optimization-1/blob/526d0e871b5cb2d2e35612f71123754c50f134ef/checks/static/controls/validation-test-contract/check.py
- https://github.com/anthology-research/inference-optimization-1/blob/main/docs/contributor-guide/implementation-guide.md#33-build-validation-in-the-agents-workspace

Therefore the proposed engineering-only validation.json replacement cannot be
applied as written: it removes mandatory output and changes validation/verifier
scoring parity. The retained interface has an explicit contract-based reason.
This does not prove that a world-readable clipping implementation is secret.
It remains readable, and that limitation is disclosed. instruction.md and
ordinary printed/quick feedback describe engineering metrics and the explicit
engineering target, without the reward formula.

The staged minor patch removes proposal-review framing from the agent contract
and fixture comments. It retains the exact mapping algorithm and disjointness
rule. The hidden suite configuration and oracle are not installed in the agent
workspace. A visible validation draw parameter provides no private source
values or expected destination bytes; every call still uses fresh non-answer
contents and full byte checks. The QA itself describes the disclosure impact as
limited. This is the reasoned disposition for retaining the reproducible input
generator; it is not a claim of reviewer acceptance.

The output-format objection is justified by a mandatory deployed rule. The
framing cleanup is implemented in the staged patch. Publish the justification
with the correction only after explicit permission; no response has been sent.
