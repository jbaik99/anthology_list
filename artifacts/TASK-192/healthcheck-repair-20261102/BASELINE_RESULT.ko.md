# TASK-192 baseline 결과 — 8817daae2

- 공식 결과: https://github.com/anthology-research/inference-optimization-1/actions/runs/41377432464
- 결과 댓글: https://github.com/anthology-research/inference-optimization-1/pull/297#issuecomment-6566075049
- 실행: 승인된 `/run baseline environment=both trials=3` 한 번.
- 결론: 6개 중 5개 유효, Test 3 측정 안정성 중단으로 전체 실패.

| 결과 | Speedup | Reward | 검증 |
|---|---:|---:|---|
| test 1 | 0.999799235 | 0.000000000 | 원래 24개·대용량 15개·소스·프로토콜·14개 대조 검사 일치 |
| validation 1 | 1.000276433 | 0.005528662 | 원래 24개·대용량 15개·소스·프로토콜·14개 대조 검사 일치 |
| test 2 | 0.999811088 | 0.000000000 | 원래 24개·대용량 15개·소스·프로토콜·14개 대조 검사 일치 |
| validation 2 | 1.000010568 | 0.000211354 | 원래 24개·대용량 15개·소스·프로토콜·14개 대조 검사 일치 |
| test 3 | 없음 | 없음 | measurement_unstable |
| validation 3 | 0.999455488 | 0.000000000 | 원래 24개·대용량 15개·소스·프로토콜·14개 대조 검사 일치 |

정상 5개 모두 invalid=0. Speedup 범위 0.999455488–1.000276433, 최대 unity 편차 0.05445%. 5개만의 reward 평균은 0.001148003이며 누락 결과를 0으로 대체하지 않았다.

## 실패 원인

Test 3은 시작 healthcheck 실패가 아니다. Gen5/UVM 입장 검사를 통과한 뒤 7개 케이스를 완료했고, L=16, D=1024, pages=4, contiguous의 사전 trusted baseline-only 대조에서 중단됐다. 두 모듈 모두 변하지 않은 starter다.

각 모듈 192회 중 42회(21.875%)가 느린 군에 속한다. 일반 군 중앙값은 약 0.353ms, 느린 군 중앙값은 각각 3.260ms/3.210ms다. 느린 군 범위는 0.757–7.363ms다. 현재 1.5배·20% 조건에 실제로 걸린다. 단일 빠른 이상치 때문에 생긴 오판이라는 근거는 없다.

이 타이머는 외부 supervisor의 IPC·CUDA 실행·동기화를 포함한다. 현재 기록만으로 CPU 스케줄링, CUDA 호출, GPU 실행 중 어느 구간이 지연됐는지는 특정할 수 없다. 건강 검사 실패 기록은 0건이다.

## 조치와 다음 수정의 기준

- 이번 승인 조건은 정상 결과 6개 확인 후 /review다. 5개만 유효해 /review는 등록하지 않았다.
- 새 GPU 명령·추가 재시도·프로필 전환·코드 수정·PR 본문 변경은 하지 않았다.
- 실패 결과 폐기, guard 완화, measurement_unstable을 사전 environment_unsupported로 바꿔 좋은 호스트만 고르는 방식은 이 원인의 해결책으로 삼지 않는다.
- 새 수정안이 필요하면 신뢰된 CPU 측에서 실행 전후 스케줄링·IPC·CUDA 호출 지연을 분리하는 계측 근거를 먼저 설계해야 한다. CUDA 이벤트를 candidate worker의 점수 타이머로 바꾸거나 원시 표본을 제거하는 변경은 포함하지 않는다. 원인 분리 전에는 특정 코드 수정으로 이 지연이 고쳐졌다고 주장할 수 없다.
- 후보의 host 간 성능 편차와 최적화 headroom Major는 이 starter-only 측정으로 해결됐다고 판단하지 않는다.

원시 대조군·순서·모든 표본과 소스 지문은 baseline-result-audit.json에 보존했다.

## PR 재확인 및 동일 geometry 대조 (2026-11-02)

- PR HEAD는 8817daae2 그대로이고 최신 QA는 d91561e 대상이다. 새로운 QA 승인이나 성공한 baseline은 없다.
- Test 1도 동일 geometry의 starter slot 0에서 37/192(19.2708%), slot 1에서 32/192(16.6667%) 지연을 기록했다. Test 3만의 일회성 실패로 다루지 않는다.
- 여섯 평가의 GPU UUID는 서로 다르다. 같은 GPU를 공유한 세 반복의 충돌이라는 설명은 이 기록이 뒷받침하지 않는다.
- 현재 타이머는 supervisor의 RUN 전달부터 DONE 수신까지 측정한다. 신뢰된 worker의 CUDA 제출/동기화와 supervisor/worker 스케줄링 구간을 분리한 원시 진단은 없다. 어느 구간을 수정해야 하는지 근거 없이 확정하거나 안정성 한도를 변경하지 않는다.
- 현재 원격 Contribution Guide도 baseline 여섯 결과의 오류 없는 완료를 요구한다. baseline 실패를 QA 요청 또는 플랫폼 Check-in으로 대체할 수 없다. https://github.com/anthology-research/inference-optimization-1/blob/main/CONTRIBUTING.md
- 코드, baseline, 목표, 가중치, PR 본문 및 GPU 실행은 변경하지 않았다.
