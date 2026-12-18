# TASK-192 2차 Probe: 측정 순서와 워밍업 확인

**이 실행은 probe 8158ea1b에서 5/6개 실험 완료 후 제한시간으로 종료됐습니다.
같은 ZIP을 다시 실행하지 말고, `../large-staged-probe/`의 후속 ZIP과 안내를 사용하세요.**

업로드 파일: **hicache-page-writeback-timing-probe.zip**

1. Anthology의 TASK-192 → Baseline probe를 엽니다.
2. 이전 smoke ZIP 대신 위 **timing-probe.zip**을 업로드합니다.
3. 자동 정적 검사 통과와 잔여 시간을 확인합니다.
4. 설명란에 아래 문장을 넣고, **0시간 15분**으로 Run probe를 실행합니다.
5. 완료 또는 실패 후 Harbor job 전체 결과를 다운로드해 대화에 첨부합니다.

```text
TASK-192 timing diagnostic: compare identical kernels under the current alternating-pair protocol and after checked warm-ups, then compare staged write-back under the same warmed conditions. Two geometries only; no formal score or calibration.
```

실험은 두 geometry(4 MiB 및 1 GiB payload)에서 다음을 실행합니다.

| 실험 | 워밍업 쌍 | 측정 쌍 |
|---|---:|---:|
| 같은 baseline 커널, 현재 반복 방식 | 0 | 5 |
| 같은 baseline 커널, 워밍업 적용 | 2 | 6 |
| baseline vs staged, 워밍업 적용 | 2 | 6 |

각 쌍은 실행 순서를 번갈아 바꿉니다. 워밍업도 매 호출마다 새 목적지와 전체
정확성 검사를 사용하며, 성능 요약에는 측정 쌍만 포함됩니다. 예상 완료 기록은
6개 experiment, 총 42쌍/84호출입니다. 같은 커널의 배율이 1에 얼마나 가까운지와
순서에 따른 차이를 먼저 해석해야 합니다. Staged 결과만 골라 성능 향상으로 보지 않습니다.

내부 진단 예산은 12분입니다. 시간 초과 시에도 진행된 쌍과 로그를 저장합니다.
일부 결과만 나온 경우 같은 ZIP을 바로 반복하지 말고 로그를 먼저 확인합니다.
실행이 끝나면 `HICACHE_TIMING_RESULT`와 최종 `status: completed`를 찾을 수 있습니다.
`completed`는 실행/정확성 검사가 끝났다는 뜻이며, 측정 안정성이 확인됐다는 뜻은 아닙니다.

상세 보고서는 `/logs/agent/hicache-timing-probe/timing-report.json`과 캡처된
`/workspace/submission/summary.md`에 있습니다. 이전과 같이 전체 Harbor job을 보내면 됩니다.

일반 baseline/evaluator/target과 이전 업로드 ZIP은 변경하지 않았습니다.
이 ZIP은 진단용이며 정식 PR 제출 파일이 아닙니다. 원격 실행, Commit, Push는
준비 과정에서 수행하지 않았습니다.
