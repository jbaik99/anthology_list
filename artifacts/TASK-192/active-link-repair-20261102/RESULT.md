# af5b6ca2f 승인 실행 결과

커밋·푸시, static, no-op은 완료했습니다. 승인된 baseline 명령은 정확히 한 번 실행했습니다. Validation 3개와 Test 1·2는 정상 완료됐고 Test 3은 측정 안정성 검사에서 중단됐습니다. 6개 정상 완료 조건을 충족하지 못해 `/review`를 게시하지 않았습니다. 추가 GPU 실행, PR 본문 수정, 플랫폼 제출은 하지 않았습니다.

- 소스: `af5b6ca2f75a4fbe76cc43277b606bda1ce185b6`
- [Static 통과](https://github.com/anthology-research/inference-optimization-1/actions/runs/41448180161)
- [No-op 통과](https://github.com/anthology-research/inference-optimization-1/actions/runs/41448726258)
- [공식 baseline 결과](https://github.com/anthology-research/inference-optimization-1/actions/runs/41470129021)
- [결과 댓글](https://github.com/anthology-research/inference-optimization-1/pull/297#issuecomment-6578072408)

| 환경·회차 | 동일 구현 speedup | reward | 결과 |
|---|---:|---:|---|
| Validation 1 | 0.999335 | 0 | 정상 |
| Test 1 | 0.999860 | 0 | 정상 |
| Validation 2 | 1.000787 | 0.015739 | 정상 |
| Test 2 | 0.999696 | 0 | 정상 |
| Validation 3 | 0.999775 | 0 | 정상 |
| Test 3 | 미산출 | 미산출 | measurement_unstable |

위 값은 동일 starter 비교의 측정 안정성 값입니다. 최적화 구현의 개선폭을 측정한 결과가 아닙니다. 정상 5개 각각에서 원래 24개 동일 가중치와 대용량 15개 포함, 28개 전체 검사, 14개 안정성 검사, 소스·프로토콜 해시, 공식 결과 포인터를 확인했습니다.

## Test 3의 실제 실패

16 layers × width 1024 × 4 pages, contiguous, 16 MiB의 `after` 대조 검사에서 192개 pair의 speedup이 **0.9858501257553518**로 나왔습니다. 같은 baseline 두 개가 1.415% 달라 기존 1% 제한에 걸렸습니다. `RewardFileNotFoundError`는 그 중단 뒤 결과 파일이 생성되지 않아 나타난 후속 오류입니다. 누락된 값을 0으로 채우지 않았습니다.

시간순으로 48개씩 나눈 집계는 1.000849 → 0.996662 → 0.997846 → 0.980741입니다. 후반에 두 모듈의 시간 분포가 달라졌습니다. CPU 문맥 전환 관측만으로 원인을 설명할 수 없고, 이 기록만으로 드라이버·GPU·CPU 중 하나에 원인을 단정할 수 없습니다.

이번 48개 사전 검사 기록은 cold와 active가 모두 32 GT/s x16입니다. 링크 관측 갱신 코드가 실행됐지만, 이번 묶음에는 실제 cold Gen4 → active Gen5 전환 사례가 없었습니다. 이전 실패 호스트의 시스템 최대 Gen4 기록을 이번 결과로 뒤집지 않습니다.

## 다음 수정의 근거와 한계

[사람 리뷰](https://github.com/anthology-research/inference-optimization-1/pull/297#discussion_r4416472708)는 실행 순서별 중앙값의 기하평균을 제안했습니다. 현재 소스는 실행 순서별 각 모듈 지연시간의 Q25 비율을 사용합니다. 따라서 같은 pair의 비교보다 각 분포의 빠른 쪽 꼬리 차이에 민감할 수 있습니다.

원본 파일만 사용해 사람 리뷰의 paired-ratio 중앙값을 보조 분석했습니다. 현재 실패 대조 검사는 0.997410603이었고, 현재 완료된 74개 대조 검사 모두 기존 1%·slow-mode 제한 안에 있었습니다. 이전 41001·8817의 지속적인 느린 모드 실패는 같은 20% 제한에서 계속 실패했습니다. 이 분석은 측정 집계 수정의 구체적 검토 근거입니다. 사후 분석으로 공식 실패를 성공 처리하거나 중단 후 미실행 케이스를 채울 수는 없습니다.

**현재 PR 소스·공식 통계·임계값은 변경하지 않았습니다.** 새로운 집계 방식을 반영하려면 두 런타임과 관련 설명·검사를 함께 변경하고, 승인받은 새 소스에서 정식 검증해야 합니다. 이 보조 분석은 성능 headroom Major의 새 해결이나 QA 통과 증명이 아닙니다. 기존 합의대로, 검증을 완성한 뒤 남은 최적화 범위의 한계를 공개해 사람 Check-in 심사에 제출하는 방향을 유지합니다.

전체 수치와 검사 결과는 `baseline-v11-audit.json`, 재현 방법은 `audit-completed-baseline.py`, 실행 이력은 `execution.json`에 있습니다.
