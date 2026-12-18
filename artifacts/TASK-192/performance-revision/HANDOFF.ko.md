# TASK-192 성능 구현과 다음 실행

이 문서와 같은 폴더의 hicache-performance-55min.zip이 현재 패키지다. qa-revision 폴더의 이전 진단 ZIP은 사용하지 않는다.

단순 비교군에는 flat 128-bit 벡터화까지 포함했다. 추가 구현은 warp 단위 주소 재사용/형상 특수화, 4쌍 K/V 레지스터 버퍼링, 두 가지 host-store 정책, source-major gather와 1/2슬롯 조합이다. 30개 설정을 비교한다. 성능 향상은 아직 실측 전이다.

PR: https://github.com/anthology-research/inference-optimization-1/pull/297

2026-10-28 확인 기준 원격 HEAD는 `7829405`, Draft 상태다. 로컬 HEAD는
`90d24e0`이며 수정본은 아직 커밋하지 않았다. 추가 GPU 작업도 요청하지 않았다.

## 예산 확인

- PR 비용 기록: 누적 **$14.42 / 권장 $1,500**, 차액 **$1,485.58**.
- 직전 공식 baseline 비용: **$14.32**. 향후 실행의 견적은 아니다.
- 출처: https://github.com/anthology-research/inference-optimization-1/pull/297#issuecomment-6461131817
- 플랫폼 Baseline probe의 과제당 H100 2시간은 위 금액과 별도다. PR에는 현재 남은 probe 시간이 없다.
- 현행 규정: https://github.com/anthology-research/inference-optimization-1/blob/96127bac465936c0f0f1f9153ba4ca0ef0e35cf3/docs/TASK_REQUIREMENTS.md
- GitHub `mode=probe`는 폐지되었다. `/run baseline`은 원격 PR의 canonical baseline을 실행하며 이 진단 ZIP을 실행하지 않는다.

## 완료한 로컬 검증

- CPU 테스트 51개 통과, skip 없음. 실제 Python supervisor와 CPU C++ 통신 상대를 연결한 전달/검증 테스트 포함.
- 저장소 정적 검사: 25 PASS, 1 advisory, 0 FAIL. advisory는 필수 reward 아티팩트 처리 코드의 노출에 관한 것이며 AUTHOR_NOTES에 설명했다.
- 87개 파일 전부를 새 파일로 간주해 `git diff --no-index --check` 검사: 오류 없음. 새 파일도 포함했다.
- Python AST, JSON, shell 구문 검사 및 양쪽 runtime/starter 일치 확인.
- 수정한 CUDA worker의 x86_64 C++ 컴파일과 비교 커널의 SM90 cubin 생성 성공. 추가 최적화 커널 세 개는 각각 56 registers, spill 0이다. GPU 실행 및 Docker 이미지 빌드는 아니다.
- 자세한 근거: `cpu-tests.log`, `source-validation.json`, `static-checks.md`, `worker-build.json`, `device-build.json`.

## 만들어 둔 파일

1. `hicache-performance-55min.zip`: 플랫폼 진단용. 내부 측정 상한 3300초(55분), 정상 baseline.sh 변경은 ZIP 내부에만 존재한다.
2. `hicache-task-source.zip`: 정상 태스크 소스 보관본. baseline.sh는 starter를 복사한다.
3. 각 manifest: 파일별 SHA-256 및 ZIP SHA-256. 두 ZIP의 내용 차이는 진단 진입점을 추가한 baseline.sh 하나다.

55분은 실행 상한이며 실제 완료시간을 보장하는 숫자가 아니다. 첫 ZIP은 플랫폼에서
60분을 배정할 수 있을 때 사용할 수 있다. 잔여 시간이 그보다 작다면 이 ZIP을 그대로
실행하지 않고 다음 인자로 실제 배정에 맞게 다시 패키징한다. 이 세션에는 플랫폼
업로드/실행 연결이 없어 작성자의 Baseline probe 화면에서 업로드해야 한다.

```bash
python3 tasks/hicache-page-writeback/solution/qualification/package_probe.py \
  --probe qualification --qualification-budget-seconds 3300 \
  --output /absolute/path/new-qualification.zip
```

플랫폼 use case:
`TASK-192 performance: compare 30 profiles including tuned upstream, flat vectorization, warp-row direct copies and optimized one/two-slot gathering across 24 workloads, with complete correctness and placement checks.`

## GPU 결과 이후 순서

1. 첫 진단에서 launch sweep, 단계별 개선, 측정 잡음, NUMA/PCIe, 전체 검증 비용을 함께 수집한다. `qualification.json`이 `completed`인지 확인한다. 실패/예산 종료는 완료로 취급하지 않는다.
2. 첫 결과의 `chosen-baseline.json`, `confirmation-plans.json`을 각각 `solution/qualification/fixed-baseline.json`, `fixed-confirmation-plans.json`으로 사용해 두 번째 호스트를 검증한다. 두 번째는 survey를 생략하며 같은 설정을 검증한다. 남은 시간과 첫 실행 시간을 보고 예산을 정한다. 다른 GPU UUID만으로 다른 host class라고 간주하지 않는다.
3. `analyze_qualification.py host-a/qualification.json host-b/qualification.json --output comparison.json`으로 비교한다. 소스/설정 일치, 전 케이스/음성 대조군/동일 커널 잡음/단순 조합 이후 추가 개선을 확인한다. 1.20x와 추가 개선이 실제 달성되었다고 아직 주장하지 않는다.
4. 실측으로 선정한 global launch를 두 starter에 똑같이 반영한다. 측정된 reference 소스와 plan을 보관하고 문서/target을 근거와 일치시킨다. GPU 결과가 부족하면 부족한 케이스와 필요한 실행을 보고한다.
5. 사용자 승인 후에만 bot 통계 커밋과 로컬 변경을 정리하고 commit/push한다. 원격 bot 커밋은 task.toml 통계 두 줄만 변경했다. 로컬 수정본은 그 실측값을 이미 보존했다. 강제 push는 필요하지 않다.
6. 새 revision의 static/no-op 통과 후 PR에 `/run baseline environment=both trials=3`를 실행한다. 세 쌍의 validation/verifier 결과가 새 측정 코드와 확정 starter를 검증해야 한다. 그 뒤 `/review`와 발견사항 처리를 완료한다.
7. GitHub Ready for review와 Anthology Submit for Check-in을 진행한다. 사람의 Check-in 승인 이후 `/calibration agents=astra,opus trials=1,1`, 유효한 결과에 따른 target 반영, `/run agents=grok-latest,astra,opus trials=4,1,1`, reference 패키지와 `/reference`, Final Sign-off 순서다.

현재 unresolved 핵심은 GPU의 실제 headroom, host 간 일관성, 새 timing의 잡음과
full-validation 실행시간이다. 코드와 CPU 테스트 준비 완료를 이 증거의 완료로 바꾸어
보고하지 않는다. 일반 baseline 재실행만으로 launch sweep과 headroom 증거가 생기지는 않는다.

커밋 메시지 초안:

```text
Fix HiCache validation overhead and add baseline qualification
```

실측 baseline 선정까지 반영한 뒤에는 메시지를 다음처럼 바꾼다:

```text
Qualify HiCache baseline and fix validation measurement
```
