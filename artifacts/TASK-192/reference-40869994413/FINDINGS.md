# Verified findings: 352241a1

The artifact archive SHA256 is 2e4a7fbbf5af60bf6164d3133d143ddba35396cb135ef40b8ce296d03f5b95aa.
All available evaluations used submission hash d213945af109a14e34633416292cdb41bf174f848e691e0b0678f119d178bf89.

| Trial/split | Primary speedup | Reward | Large aggregate |
|---|---:|---:|---:|
| 1 validation/test | Missing; admission refused before any case | Missing | Missing |
| 2 validation | 1.0595524209 | 1 | 0.9857987384 |
| 2 test | 1.0468929226 | 0.9378584528 | 0.9569215127 |
| 3 validation | 1.0632679940 | 1 | 0.9394157747 |
| 3 test | 1.0610504600 | 1 | 0.9268621625 |

Every completed evaluation checked all 43 cases and had invalid=0. The old
nested-control timeout was absent. The collection workflow requires both result
files from every planned trial; trial 1 supplied neither, so the job failed.
The reward below 1 in trial 2 test is not the missing-results failure cause.

Trial 1's proprietary 610.43.02 banner is not accepted by module_flavor in
runtime/uvm_guard/driver_adapter.h. The open version has an audited adapter;
allowing the proprietary banner without its audit would weaken the isolation
boundary. Retrying the same unconstrained scheduling may hit the same problem.

The large-transfer regressions are not merely a single outlier: both test
splits report all 15 large cases slower. In test trial 3, the 1 GiB contiguous
case baseline pairs are about 20.6 ms and candidate pairs about 24.0 ms across
all six pairs. Source-level hypotheses about register reduction did not ensure
large-transfer performance. This finding must not be hidden behind primary reward.

No task source, commits, PR comments or GPU runs were changed in this inspection.
