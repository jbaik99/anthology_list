# TASK-192 — 측정 예산 초과 수정

현재 상태: 로컬 수정·CPU 검증 완료. Commit, push, GPU 재실행은 하지 않았다.

## 이번 실패에서 확인한 사실

- PR #297의 no-op은 통과했다.
- 진단 작업 40669358188, 커밋 257ad41은 메모리 격리 검사와 오답 대조군 5개를 통과했다.
- 3300초 예산 중 60초를 남기는 종료 조건에 따라 3243.76초에 `incomplete_budget`으로 종료했다.
- 24개 중 22개 케이스가 완료됐고 다음 케이스 일부를 포함해 1323개 비교 쌍이 보존됐다.
- 해당 쌍의 누적 시간은 측정 대상 13.48초, 초기화 841.30초, 결과 검사 2260.38초였다.
- 이후 일반 validation은 약 792초 실행됐다. reward가 기록됐어도 진단 종료 코드가 4라서 전체 baseline은 실패했다.
- 부분 결과의 가장 빠른 고정 구성은 기존 starter 대비 약 1.092배였다. 1.20 목표 달성이나 강한 단순 구현 이후의 충분한 개선 여유는 입증되지 않았다.

## 수정 내용

1. 정답을 supervisor의 보호된 CPU 메모리에 연속 배열로 한 번 구성하고 재사용한다.
2. 모든 목적지·원본 바이트를 libc memcmp로 정확히 비교한다. 실패 위치만 기존 페이지/레이어 단위로 찾는다.
3. 매 실행 전 목적지와 원본 초기화, 실행 후 전체 snapshot·guard 검사는 유지한다.
4. 사전 탐색을 2쌍에서 1쌍으로 줄이고 실행 명령이 동일한 구성은 명시적인 alias 기록으로 합친다. 30개 구성과 24개 케이스는 유지한다.
5. 최종 확인은 여전히 2회 warmup·5회 측정이다. identity는 같은 worker의 baseline module 0을 두 번 실행하며 별도 기록한다.
6. 경계 조건 검사에서 같은 geometry의 worker·fixture를 재사용한다.
7. GPU snapshot 전송 시간과 CPU 정답 비교 시간을 따로 기록한다.
8. 진단 상한은 6000초로 설정한다. 전체 runner 7200초에서 일반 validation에 1200초를 남긴다.

## 검증과 추산

- CPU 테스트 59개 통과. 테스트 로그: cpu-tests.log.
- 정적 검사 25 PASS, 1 WARN, 0 FAIL. 기존 필수 reward 출력 관련 경고다.
- 모든 파일 공백·구문 검사 및 runtime 양쪽 사본 일치 확인.
- 로컬 ARM CPU에서 L32/D1024/P16 전체 바이트 비교 중앙값 0.346초 → 0.239초, 약 31% 감소.
- 정답 캐시 생성은 이 CPU 실측에서 0.887초, 추가 private memory 1 GiB. 최대 geometry에서는 추가 2 GiB.
- CPU 결과는 GPU 커널 속도 향상이나 hosted 전체 실행 시간 단축의 실측 증거가 아니다.
- 이전 hosted 비교 비용을 사용하고 CPU 최적화의 이득은 계산에서 제외한 예상: 진단 약 92.5~93.8분.
  전체 확인 구성이 모두 다르다고 보수적으로 계산하고 기타 작업에 600초를 추가했다.
- 이전 일반 validation 13.2분을 더하면 약 106~107분. 이미지 준비·큐 대기는 별도이며 새 호스트 완료 시간의 보장이 아니다.
- budget-estimate.json과 cpu-oracle-benchmark.json에 계산 및 원시 시간을 보존했다.

## 다음 실행

사용자가 이 수정본을 commit/push한 뒤 push 검사가 통과하면, 같은 Draft PR에 한 번만 요청한다.

`/run baseline environment=starter trials=1`

권장 commit 메시지:

`Reduce HiCache qualification overhead and budget from measured costs`

결과 확인 순서: diagnostic completed → controls/edge 검사 → identity 잡음 → 튜닝 baseline 대비 개선 → 강한 단순 구현 대비 추가 개선.
완료·성능 조건을 충족하기 전에는 정식 baseline 확정이나 재리뷰 완료를 주장하지 않는다.
실패·미완료 시 자동 재실행하지 않는다.
