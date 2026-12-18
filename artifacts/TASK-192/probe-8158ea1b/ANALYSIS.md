# TASK-192 2차 Probe 실패 분석 — 2026-10-28 (한국 시간)

## 원인

실패 원인은 직접 설정한 **720초(12분) 진단 제한시간 초과**입니다.
큰 입력에서의 데이터 준비, 프로세스 간 전송, 전체 정답 검증 비용을 과소평가했습니다.
전체 실행을 15분 예약 안에 완료할 수 있을 것으로 본 추정이 부족했습니다.

정확한 오류는 `EnvironmentFailure: Full validation deadline exceeded`이며,
마지막 실험 `L64_staged_warmed_warmup_pairs_1`에서 `Worker.prepare -> send -> wait_io`
진입 시 발생했습니다. 보고서의 최종 경과 시간은 fixture 생성과 정리 작업을 포함해
738.476초입니다. CUDA 호출 제한시간 초과나 출력 불일치가 기록된 것은 아닙니다.

Agent 이미지 준비/healthcheck, baseline 및 staged 컴파일은 성공했습니다.
Worker의 pageable_access와 host_page_tables는 모두 0이고 UID는 2000이었습니다.
`agent/exit-code.txt`가 1이므로 사이트의 failed 표시는 맞습니다. 최상위 Harbor
요약의 n_errored_trials=0만으로 성공이라고 판단하면 안 됩니다.

## 보존할 결과

6개 experiment 중 5개가 완료됐으며, 34쌍/68호출의 전체 정확성 검사가 통과했습니다.

| 입력 | 비교 방식 | baseline/candidate 중앙 배율 |
|---|---|---:|
| 4 MiB | 같은 커널, 기존 5쌍 교대 측정 | 0.969736 |
| 4 MiB | 같은 커널, 워밍업 후 교대 측정 | 0.988576 |
| 4 MiB | staged, 워밍업 후 교대 측정 | 0.953241 |
| 1 GiB | 같은 커널, 기존 5쌍 교대 측정 | 1.002479 |
| 1 GiB | 같은 커널, 워밍업 후 교대 측정 | 0.998667 |

같은 커널에서 큰 입력의 배율은 거의 1입니다. 작은 입력의 시간 분산은 여전히
존재합니다. 작은 입력의 staged 비교는 성능 향상을 보이지 않았습니다. 이 결과는
한 노드의 제한된 실험이며, 전체 24개 case 목표나 지속적인 최적화 여지를 증명하지 않습니다.

미완료 실험은 **1 GiB 입력의 staged_warmed** 하나입니다. 완료된 warm-up 및
measured pair가 모두 0이므로 이 실험의 성능 수치는 없습니다.

## 수정한 다음 패키지

누락된 실험만 실행하는 `hicache-page-writeback-large-staged-probe.zip`을 준비합니다.
큰 입력의 geometry, seed, 워밍업 2쌍, 측정 6쌍과 전체 검증을 그대로 유지합니다.
이미 끝난 다섯 실험은 반복하지 않습니다. 전체 84호출에서 필요한 16호출로 줄어듭니다.

준비·검증 비용을 정확히 파악할 수 있도록 fixture 생성, worker 준비, 데이터 준비,
출력 검사 시간도 추가로 기록합니다. 실제 성능 측정 구간과 정식 평가기는 변경하지 않습니다.
이 실험은 아직 GPU에서 실행하지 않았습니다.

원본 자료는 같은 폴더의 `probe-task__NJv8KE7/`에 보관했습니다.
