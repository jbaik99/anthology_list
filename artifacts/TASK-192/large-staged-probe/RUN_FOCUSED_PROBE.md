# TASK-192 미완료 실험만 실행하기

**상태 갱신: probe 26ca10c0에서 HMM이 켜진 노드가 배정되어 실행 전 거부됐습니다.
이 ZIP을 바로 반복 실행하지 마세요. `../probe-26ca10c0/SUPPORT_REQUEST.md`의
환경 문의를 먼저 확인해야 합니다. 아래는 해당 실행에 사용한 원래 안내입니다.**

업로드 파일: **hicache-page-writeback-large-staged-probe.zip**

2차 timing Probe는 제한시간 초과로 6개 실험 중 마지막 하나를 마치지 못했습니다.
완료된 다섯 실험은 보존했습니다. 이 ZIP은 누락된 큰 입력의 staged 비교만 실행합니다.

1. Anthology → TASK-192 → Baseline probe를 엽니다.
2. 위 **large-staged-probe.zip**을 업로드합니다. 이전 timing-probe.zip을 다시 올리지 않습니다.
3. 자동 정적 검사와 잔여 할당량을 확인합니다.
4. 아래 설명을 붙여 넣고 **0시간 15분**을 선택해 Run probe를 실행합니다.
5. 완료 또는 실패 후 Harbor job 전체 결과를 다운로드해 이 대화에 첨부합니다.

```text
TASK-192 focused continuation: run only the unfinished 1 GiB staged write-back comparison, with two checked warm-up pairs and six alternating measured pairs. Retain complete correctness checks and record preparation/inspection costs separately. The five completed timing experiments are not repeated.
```

실험은 L=64, D=1024, pages=64, scattered mapping입니다. 워밍업 2쌍과 측정 6쌍,
총 16호출입니다. 모든 호출마다 목적지 초기화와 전체 정확성 검사를 유지합니다.
내부 예산은 기존과 같은 12분이며, 한 실험만 실행하도록 범위를 줄였습니다.

성공하면 보고서에 `selection.case=large`, `selection.profile=staged_warmed`,
`planned_calls=16`, `status=completed`가 표시됩니다. experiment는 하나이며,
warmup_pairs 2개와 measured_pairs 6개가 있어야 합니다. 완료 여부와 별도로
성능 결과는 로그를 보고 해석해야 합니다.

보고서: `/logs/agent/hicache-timing-probe/timing-report.json`

사본: 캡처된 `/workspace/submission/summary.md`

이번에는 fixture 생성, worker 준비, 각 호출의 prepare/inspect 시간도 별도로
기록합니다. 정식 평가 코드, 제출 baseline, 목표 성능은 변경하지 않았습니다.
준비 과정에서 원격 실행, Commit, Push는 하지 않았습니다.
