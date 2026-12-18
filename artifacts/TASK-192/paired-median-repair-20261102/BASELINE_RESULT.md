# Baseline result — d39640191

Code commit: `d39640191e937222794010763d7453d0f817cd94`.
Current PR HEAD: `f80c096bc0c49bd0d75fb7cbdc232286142ddd7d`, added by github-actions[bot] for measured baseline statistics only. The diff changes two task.toml metadata entries; runtime and GPU code are identical.

[Official baseline result](https://github.com/anthology-research/inference-optimization-1/actions/runs/41498073106) · [Published measurements](https://github.com/anthology-research/inference-optimization-1/pull/297#issuecomment-6582047324)

All six outcomes completed normally. Each has all 28 cases, the original 24 equal-weight primary cases including fifteen large cases, and fourteen passing trusted identity controls. Raw pair summaries, full-control summaries, aggregate metrics, source and timing receipts, accepted result pointers and reward files match.

| Trial | Environment | Identity speedup | Reward | Latency ms | Payload GB/s | PCI / NUMA |
|---|---|---:|---:|---:|---:|---|
| 1 | validation | 0.999844549 | 0.000000000 | 6.001615 | 45.983897 | 0000:06:00.0 / -1 |
| 1 | test | 0.999901416 | 0.000000000 | 6.003195 | 46.098044 | 0000:06:00.0 / -1 |
| 2 | validation | 1.000764295 | 0.015285895 | 6.019295 | 45.869497 | 0000:3b:00.0 / 0 |
| 2 | test | 1.000018319 | 0.000366386 | 5.962868 | 46.866454 | 0000:0a:00.0 / 0 |
| 3 | validation | 1.000582933 | 0.011658656 | 5.941514 | 46.890194 | 0000:0a:00.0 / 0 |
| 3 | test | 1.000445791 | 0.008915817 | 5.975925 | 45.912636 | 0000:00:09.0 / -1 |

Validation mean reward: **0.00898151698495**, sample standard deviation **0.00798686108074**.
Test mean reward: **0.00309406742408**, sample standard deviation **0.00504510968460**.

All 84 trusted controls pass. Their identity speedups range from 0.993466177 to 1.008792620.

These are unchanged-starter-versus-starter measurements that characterize measurement noise. They do not measure a new optimized reference. No /reference, profile switch, probe or additional comparison was executed. PR body remains unchanged at the user’s instruction.

[Automatic QA requested](https://github.com/anthology-research/inference-optimization-1/pull/297#issuecomment-6589831847) on the same source plus statistics-only writeback. [QA run](https://github.com/anthology-research/inference-optimization-1/actions/runs/41535801850). QA completed with two Major and three Minor findings in comment 6590039812. The review recognizes the lower baseline noise and retains the headroom and candidate-host findings. No platform submission has been made.

Artifact 13168160833 SHA256: `1ccb6e86f6b3dff08d382723f050b873d36e697b57652f635b0f134a11800977`. Full verification is in baseline-v12-audit.json.
