@niy-ati, the v12 timing repair now has six successful canonical baseline evaluations on `d39640191`; current HEAD `f80c096` adds only their measured statistics. The original 24 equal-weight cases, fifteen large cases and launch-tuned SGLang baseline are unchanged.

[Collection 41498073106](https://github.com/anthology-research/inference-optimization-1/actions/runs/41498073106) gives validation mean reward **0.0089815** and test mean **0.0030941**. Identity speedups are **0.999845–1.000764**; all 84 trusted controls pass. Every timed call retains its fresh destination, full oracle checks and separate supervisor timing. This supplies new evidence for the identity-noise finding.

[The latest QA](https://github.com/anthology-research/inference-optimization-1/pull/297#issuecomment-6590039812) retains two performance blockers:

- The cooperative SM-output reference's three valid historical measurements are 1.02188–1.03293x. There is no v12 reference-versus-vector/launch separation result.
- Candidate-specific host consistency remains open. The earlier bulk-output 0.911x VM result is retained. The current v12 run on `00:09.0` measures starter identity; it does not establish the current reference's behaviour there.

Could you give an explicit Check-in disposition on the roughly 3% original equal-weight range, as the QA's reviewer-sign-off alternative proposes, and on the candidate-host finding separately? The matrix, baseline, target and valid historical results remain unchanged.

For the minors, the proposed engineering-only `validation.json` output conflicts with the deployed [validation/test contract](https://github.com/anthology-research/inference-optimization-1/blob/526d0e871b5cb2d2e35612f71123754c50f134ef/checks/static/controls/validation-test-contract/check.py), which requires both entrypoints to emit `reward.json` with numeric `reward` and `invalid`. This explains retaining that output interface; readable reward implementation details remain disclosed for your assessment.

Both validators enforce Gen5, but the package cannot guarantee that the provider replaces an off-class agent host; the rollout-host policy still needs a disposition. The new metadata/contract inconsistency has a documentation-only correction prepared: paired-median metric descriptions, the actual baseline collection reference and Gen4 refusal wording. Its executable sources and v12 timing receipt are unchanged. Please confirm whether that documentation amendment can retain the verified runtime measurements, before it is published.
