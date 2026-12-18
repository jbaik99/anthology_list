# TASK-192 첫 Probe 결과 — 2026-10-28 (한국 시간)

첫 GPU 점검은 성공했습니다. Harbor는 trial 완료, 오류 0건을 기록했고 자체
probe-report.json도 `status: passed`입니다. 9개 점검이 모두 기록되어 있습니다.

| 확인 항목 | 결과 |
|---|---|
| Agent 이미지 준비와 healthcheck | 성공 |
| baseline / staged / negative control CUDA 컴파일 | 성공 |
| Direct 복사: 빈 요청·경계·흩어진 페이지 | 4개 통과 |
| Staged 복사: 일부 chunk·slot 재사용·큰 geometry | 3개 통과 |
| no_copy / already_there | 둘 다 출력 불일치로 정상 거부 |
| Worker 실행 계정 | UID 2000 |
| pageable_access / host_page_tables | 모두 0 |

GPU는 NVIDIA H100 80GB HBM3, 드라이버는 580.159.03, nvcc는 12.8.93입니다.
자체 진단은 50.214초, Harbor 전체 작업은 약 1분 52초였습니다. 캡처된
`kernels.cu`와 `plan.json`은 로컬 starter와 바이트 단위로 일치합니다.

## 성능 숫자는 아직 결론으로 사용하면 안 됩니다

동일한 direct 커널인데도 두 번째 실행이 더 빨랐습니다.

| L=16, D=256 요청 | 첫 번째 (ms) | 두 번째 (ms) | 겉보기 배율 |
|---|---:|---:|---:|
| 1 page | 0.384 | 0.149 | 2.58x |
| 3 pages | 0.477 | 0.243 | 1.96x |
| 4 pages | 0.579 | 0.367 | 1.58x |

코드가 같으므로 이 차이는 최적화 성과가 아닙니다. 첫 실행 효과, 실행 순서,
스케줄링 등의 원인을 분리해야 합니다. 이번 단일 쌍 측정만으로 정식 평가기의
5쌍 교대 측정도 편향됐다고 단정할 수는 없습니다.

Staged에서 나온 1.71x / 1.43x / 1.21x도 같은 이유로 잠정 수치입니다.
24개 전체 case의 1.20x 달성 또는 충분한 최적화 여지를 입증한 결과가 아닙니다.

## 아직 확인하지 않은 것

- 별도 verifier 이미지의 빌드와 실제 평가 실행, public/protected 전체 검증.
- 나머지 negative control, 전체 제출 실패·인프라 실패 분류.
- 반복 측정 안정성, CPU/NUMA 배치, 강한 baseline 대비 남은 최적화 여지.
- HMM이 켜진 다른 노드의 호환성. 이번 노드가 gate를 통과한 것만 확인했습니다.

이번 실행은 `verifier.disable=true`인 Probe입니다. reward가 없고 최상위
요약에 mean 0.0이 보이는 것은 최적화 점수 0점을 받았다는 의미가 아닙니다.
새 안내에 나온 `gpu_environment.json`은 이 archive에 없으며, 자체 수집한
nvidia-smi 및 topology 기록을 사용했습니다.

## 다음 실행

동일 커널의 현재 반복 방식과 워밍업 후 반복 방식을 비교한 다음 staged를
같은 조건으로 비교하는 2차 진단 ZIP을 준비했습니다. 정식 평가 코드는 그대로입니다.
2차 결과를 바탕으로 측정 방법을 조정할 필요가 있는지 판단합니다.

원본 증거는 같은 폴더의 `probe-task__KzWPykQ/`에 보관했습니다.
