# TASK-192: 조사 결과와 현재 수정본

현재 상태: **로컬 수정·검증 완료, GPU 성능 미측정. Commit/push/원격 실행 없음.**
기존 HEAD는 `eb39995a6b4b9e45fc572f58a38c0699aed4c924`이며 수정 사항은 unstaged 상태입니다.

## 확인한 원인과 구현

- 기존 원격 측정: 개선안 1.0240665배, 목표 1.20배 미달. 단순 개선 대비 이득
  2.57%는 동일 baseline 비교에서 관찰된 변동 6.40%보다 작았습니다.
- 작은 입력에서는 worker 통신 지연이 전체 측정값과 비슷했습니다. CPU 준비
  확인 뒤 요청을 내보내고, 별도 CPU에서 응답을 능동 대기하도록 수정했습니다.
  모든 CUDA 작업과 최종 응답은 계속 측정에 포함합니다.
- SGLang·LMCache·NVIDIA nvbandwidth를 조사하고 새 직접 복사 커널 4개를
  구현했습니다. 8/16개 스레드 단위 복사, K/V 선행 읽기, 같은 레이어의
  연속 토큰 묶음 처리로 메모리 접근과 포인터 재조회를 줄이는 후보입니다.
- LMCache의 batch-copy 경로와 CUDA 12.8 API를 확인하고 staged plan에
  `copy_mode: "batch"`를 추가했습니다. 동일 커널·chunk·slot의 개별 복사와
  비교합니다. descriptor 생성 및 API 호출은 측정 구간 안에 있습니다.
- 전체 출력·원본·미선택 영역·인덱스·guard 검사, fresh destination 초기화,
  HMM 차단 및 negative control을 유지했습니다.

출처와 적용/제외 이유:
[RESEARCH.md](/home/ubuntu/anthology/inference-optimization-1/tasks/hicache-page-writeback/solution/comparator/RESEARCH.md).
CLO의 희소화·근사 캐시와 GPU가 읽는 완료 플래그는 이 과제에 적용하지 않았습니다.
신규 라이브러리 방식이 빨라져도, 그것만으로 지속적인 최적화 여유가 입증되는
것은 아닙니다. 성공한 표준 방식은 이후 강한 단순 비교군에 포함해야 합니다.

## 로컬 검증 결과

| 검사 | 결과 |
|---|---|
| CPU 테스트 전체 | 70개 통과, 13.742초 |
| 마지막 진행 로그 추가 후 해당 진단 테스트 | 4개 통과 |
| H100 SM90 코드 생성·어셈블 | 통과, 새 커널 4개 spill 0 |
| CUDA 12.8 헤더·stub으로 worker CPU 컴파일 | 통과 |
| 저장소 정적 검사 | 25 PASS, 1 WARN, 0 FAIL |
| Python/JSON/shell 문법, runtime 사본 일치, 공백 검사 | 통과 |

정적 경고는 기존 evaluate.py의 `reward` 필터 문자열입니다. 새 실패는 없습니다.
CPU 인덱싱 검사는 실제 커널 코드를 CPU에서 실행해 12개 특수화 형상과
일반 형상, 빈 요청, 단일 페이지, 순서가 섞인 페이지 및 경계를 검사했습니다.
CUDA 드라이버의 실제 batch-copy 동작과 GPU 성능은 원격 검증이 필요합니다.

로컬 CPU 통신 실험에서는 5ms/50ms 대기 후 기존 방식의 중앙값이
80.74/98.34µs, 새 방식이 7.06/7.48µs였습니다. 이는 **CPU 통신 수치이며
GPU 가속률이 아닙니다.** 원자료: `cpu-ipc.json`.

## 다음 실행

**수정본을 승인받아 commit/push한 뒤**, PR #297에 다음 명령을 한 번 사용합니다.
현재 원격 HEAD에는 이 수정이 없으므로 push가 먼저입니다.

```text
/run baseline environment=starter trials=1
```

수정한 `task.toml`의 `HICACHE_AUTHOR_RESEARCH=1`이
`solution/qualification/research_probe.py --budget-seconds 1800`을 선택합니다.
기존 6000초 전체 qualification sweep은 자동으로 실행하지 않습니다.

- 4MiB·64MiB·1GiB의 고정 scattered 입력에서 이전 개선안과 신규 후보 비교.
- geometry마다 실제 baseline 모듈끼리 먼저 비교. 전체 중앙값 오차 3% 초과,
  순서별 중앙값 오차 5% 초과 시 `timing_unstable`로 중단.
- 후보마다 검증하는 warmup 1쌍 + 측정 4쌍. 두 실행 순서를 각각 2회 사용.
- negative control 5개 및 새 커널의 일반 형상·빈 요청·경계 검사 포함.
- 최대 352회 호출. 매 호출 fresh reset 및 전체 검사. 중간 원자료 저장.
- 기존 실제 pair 비용으로 계산한 주요 비교 구간은 약 406~503초입니다.
  이는 준비·컴파일·입력 생성·control·edge 검사 등을 제외한 추정입니다.
  진단 전체 상한은 1800초입니다. 계산 근거: `forecast.json`.
- **이미지 준비와 이후 플랫폼의 starter 검증은 30분 제한 바깥입니다.**
  직전 실행의 후속 검증은 약 13분이었으며 이번 소요 시간을 보장하지 않습니다.

`RESEARCH_STAGE`가 진행 단계·경과·남은 시간을 출력합니다. 결과 원본은
`/logs/agent/hicache-research/research-report.json`과 retained submission의
`summary.md`에 저장됩니다. 원격 실행 결과를 분석할 때는 이 보고서를 봅니다.
**PR의 후속 reward는 제출된 starter의 값이며, 신규 후보의 가속률이 아닙니다.**

## 그 결과 다음

`completed_screen`은 부분 진단 완료입니다. 목표 달성이나 Ready for Review를
의미하지 않습니다. 신규 후보의 실제 이득·측정 변동·batch/individual 차이를
확인하고 유효한 계획을 고정한 다음 24개 전체 입력, 별도 확인 입력과 호스트에서
강한 단순 구현 대비 여유 및 1.20배 달성을 확인합니다. 전체 확인 도구도 새
커널과 batch-copy의 edge 검사를 실행할 수 있게 연결했습니다.

측정이 불안정하거나 빨라진 후보가 없다면 원자료와 실패 지점을 먼저 보고하고
그 근거로 다음 변경을 정합니다. 동일 구성의 전체 sweep을 그대로 반복하지
않습니다. 공식 baseline 및 agent rollout에 들어가기 전에는 임시 research
환경변수를 제거해야 합니다. 기존 metadata baseline 수치는 변경 전 역사값이며
이번 runtime을 검증하는 값이 아닙니다.

승인 후 사용할 수 있는 커밋 메시지:

```text
Stabilize HiCache timing and add transfer optimization candidates
```
