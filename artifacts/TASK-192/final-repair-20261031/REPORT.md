# TASK-192: 실제 작업 기록, 수정 근거와 최종 패치

기준 원격 소스는 `3aed330591f3d7fd9b26595295d025f8f79cd3b7`이다.
이번 패치는 로컬에만 있으며, 커밋·푸시·PR 본문 수정·추가 GPU 실행은 하지 않았다.
사용자가 정한 제출 기한을 넘겼고, 두 Major를 종료한 상태로 제출하지 못했다.

이 문서는 검증 가능한 실행 기록과 결정 근거를 정리한다. 파일로 보존되지 않은
과거 세션의 작업을 추측해 복원하거나, 모델 내부 사고 원문을 작업 로그로 만들지 않는다.
현재 보존된 전체 증거 목록과 Git 이력, PR 리뷰 원문을 아래에 연결했다.

## 1. 무엇을 확인했는가

- [원제안서](/home/ubuntu/.codex/attachments/41ccb178-9111-4b66-9a27-d058572f74fc/hicache_page_writeback_proposal_qa_revision.md):
  GPU→host indexed KV-cache write-back, complete-call CPU-visible latency,
  strong globally tuned baseline, 원래 8개 geometry × 3개 mapping = 24개 동일 가중치.
  페이지는 64토큰이며 페이지 내부 토큰 순서는 보존한다.
- 사용자가 제공한 Approved technical proposal review의 네 지적:
  engineering wording, 매 호출 fresh non-answer destination과 전체 검사,
  HMM으로부터 timing/oracle 격리, 올바른 rollout 절차.
- 사용자 제공 Slack 공지: 첫 obvious improvement 뒤에도 실측 가능한 추가 최적화
  여지가 있어야 하며, instruction은 간결한 Background/Task/Constraints/Success Criteria
  형식을 따른다. 목표 숫자 인상이나 baseline 약화로 headroom을 만들지 않는다.
- [첨부 Contribution Guide](</home/ubuntu/.codex/attachments/537408c9-26a9-4065-828d-33129b2230a0/Inference Optimization - Contribution Guide.pdf>):
  5일 내 Ready for Review, baseline 6개 정상 완료, Check-in 재요청과 사람 승인 절차를
  대조했다. roster·calibration·retry 조건은 아래의 더 최신 원격 문서 차이를 함께 기록한다.
- [사람 리뷰](https://github.com/anthology-research/inference-optimization-1/pull/297#pullrequestreview-5703140155):
  보안·정확성 설계는 강점으로 평가됐지만, timing 신뢰성과 일반 vector 이후의
  추가 최적화 여지가 Check-in을 막는다. 이전 QA minor도 계속 적용된다.
- [최신 QA](https://github.com/anthology-research/inference-optimization-1/pull/297#issuecomment-6540091386):
  원래 24개에서 큰 요청 15개가 이미 약 51–52 GB/s에 도달하고,
  이전 TMA와 단순 vector의 성능 구간이 겹쳤다. 1.10 달성 가능성도 근거가 부족하다.
  동일 코드의 host-state episode와 작은 표본의 잡음이 reward를 흔들었다.
- [직접 조회한 최신 원격 Contribution 요구사항](/home/ubuntu/anthology/artifacts/TASK-192/final-repair-20261031/current-task-requirements.md):
  engineering instruction 템플릿, 명시적 숫자 목표, baseline·QA·Check-in 절차,
  승인 후 calibration 및 명시적 agent trials. 현재 guide는 과거 proposal review가
  요청했던 일반적인 “Do not cheat” 문구를 blocking static check로 금지한다.
  첨부 PDF보다 현재 저장소 규칙을 우선 확인하되, 문서 내용을 사용자 승인으로 간주하지 않는다.
  원격 문서는 로컬 checkout보다 갱신돼 있었으며 Astra 제외·Argon 추가,
  calibration gate와 pre-test 전용 retry marker 규칙이 달라져 이를 반영했다.
  반환된 문서 blob SHA는 `f888bbfbc0bb00ac344885f6c1bc09c05af4c820`이다.

확인 시점의 PR HEAD도 `3aed330`이며 Ready 상태를 변경하지 않았다.
[PR·댓글·inline thread 원문 스냅샷](/home/ubuntu/anthology/artifacts/TASK-192/final-repair-20261031/github-evidence.json)에 사람 리뷰와 QA를 함께 보존했다.

## 2. 지금까지 무엇을 했고 어디서 부족했는가

보존된 기록은 정확성·격리·driver admission·측정 보정에 많은 작업이 들어갔음을 보여준다.
이 작업들은 필요했지만, 이것만으로 성능 Major가 종료되지는 않는다.
특히 컴파일·CPU 통과를 실제 GPU 개선이나 QA 통과로 연결해 안내할 근거가 없었다.

| 기록 | 확인된 결과 | 의미 |
|---|---|---|
| transfer 실험 40735478737 | 809개 checked pairs; 당시 7개 transfer 후보가 모든 screening case에서 패배 | copy-engine 경로를 다시 제시하는 것만으로 개선을 주장할 수 없음 |
| probe e8c0e2d8 | 1,484 checked pairs, selected aggregate 0.913851x | screening winner 조합도 독립 확인에서 실패할 수 있음 |
| vector `fafefc0`, 41164952768 | 5개 valid, 1개 admission 실패; valid GM 1.01912842x, Gen4 결과 포함 | 완전한 6개 qualification이 아님 |
| 이전 TMA `52e84ae9`, 41171540784 | 6개 valid; GM 1.02204015x | vector와 구간이 겹쳐 추가 headroom 입증 실패 |
| host-row `83fad76`, 41182458192 | 세 validation 모두 첫 baseline control에서 중단; candidate 미실행 | 성능 결과가 아니라 control 실패 |
| host-row `3aed330`, 41195074213 | 4개 완료·2개 중단, 전체 failure | 새 host-row는 실제 개선이 있으나 qualification 미완료 |

`3aed330`에서 Gen5 완료 3개의 속도 향상은 1.02695754x, 1.02597086x,
1.02319435x이며 기하평균은 **1.02537301x**다. 소규모 기하평균은 1.04511451x,
대용량은 1.01370756x다. Gen4 완료 결과 1.00971243x는 따로 표시하며 삭제하지 않는다.
두 test는 7개 case를 실행한 뒤 baseline-only after-control이 0.98619568x,
1.01189286x로 ±1%를 넘어 중단됐다. missing을 0점이나 성공으로 바꾸지 않는다.

원자료와 기존 실패도 보존한다:

- [실측 분석](/home/ubuntu/anthology/artifacts/TASK-192/review-repair-20261031/reference-3aed330-analysis.json)
- [대조군 정밀도 분석](/home/ubuntu/anthology/artifacts/TASK-192/read-completion-repair-20261031/control-precision.json)
- [전체 task Git 이력](/home/ubuntu/anthology/artifacts/TASK-192/final-repair-20261031/task-commit-history.tsv)
- [PR branch의 모든 로컬 Git 이력: 작성 시각과 커밋 시각, 한국 시간](/home/ubuntu/anthology/artifacts/TASK-192/final-repair-20261031/branch-commits-kst.tsv)
- [보존된 task 증거 파일 전체 목록](/home/ubuntu/anthology/artifacts/TASK-192/final-repair-20261031/evidence-inventory.json)

목록에는 현재 접근 가능한 기록만 들어 있다. Git 작성 시각을 커밋 생성·push 시각과
혼동하지 않도록 작성 시각과 커밋 시각을 별도 필드로 남긴다.
앞선 `read-completion-repair-20261031` 디렉터리의 PTX/CUBIN/compile/static 출력은
이번 register-cache 중간 빌드로 갱신됐다. 해당 중간 출력은
`layer-cache-validation/`에도 보관했다. 공식 GPU 결과 ZIP과 CPU 실행 로그는 덮어쓰지 않았다.

## 3. 성능 Major에 직접 대응한 구현

기존 8 KiB host-row TMA와 세 버퍼 파이프라인을 유지하고 다음 작업을 줄였다.
새 경로는 원래 24개 모두에 적용한다. 큰 요청을 baseline으로 우회하지 않는다.

### A. 레이어 주소를 CTA의 레지스터에 한 번만 적재

기존 launch에서 grid stride가 layer/KV 순환 길이의 배수이면, 한 CTA가 담당하는
layer group과 K/V가 호출 내내 같다. 그 조건을 코드에서 검사하고, 소유한 레이어
주소를 시작 때 한 번 읽어 고정 길이의 unrolled register cache에 보관한다.
이후 반복문에서는 token만 이동한다. partial layer group과 다른 grid는 기존
일반 host-row 경로로 처리하며, 원래 baseline으로 대체하지 않는다.

| Geometry | 레이어 주소표 읽기: 이전 → 수정 | 토큰 매핑 읽기: 이전 → 수정 |
|---|---:|---:|
| L16/D256/P4, 4 MiB | 8,192 → 1,024 | 1,024 → 512 |
| L16/D1024/P4, 16 MiB | 8,192 → 256 | 4,096 → 512 |
| L32/D256/P8, 16 MiB | 32,768 → 1,024 | 4,096 → 1,024 |
| L32/D1024/P16, 128 MiB | 65,536 → 512 | 32,768 → 4,096 |
| L64/D512/P16, 128 MiB | 131,072 → 1,024 | 32,768 → 4,096 |
| L16/D2048/P64, 512 MiB | 131,072 → 256 | 131,072 → 16,384 |
| L64/D1024/P32, 512 MiB | 262,144 → 512 | 131,072 → 8,192 |
| L64/D1024/P64, 1 GiB | 524,288 → 512 | 262,144 → 16,384 |

각 geometry는 세 mapping mode에 동일하게 적용한다. 표는 알고리즘의 읽기 횟수다.
이전 global load가 실제로 L1에 hit하는지, 그 지연이 얼마나 가려지는지는 이 표로
증명할 수 없다. 읽기 감소 배수를 속도 향상 배수로 주장하지 않는다.

### B. 현재 페이지의 source/destination 인덱스 재사용

원제안서·ABI가 보장하는 64토큰 page 내부 순서를 활용한다.
현재 페이지의 시작 index를 읽은 뒤 내부 token offset을 더한다.
입력 프리페치는 출력보다 앞서 진행하므로 source와 destination에 별도 cache를 둔다.
페이지가 바뀔 때 새 mapping을 읽고, cache는 매 kernel launch마다 빈 상태로 시작한다.
이전 호출의 입력·출력이나 답을 저장하지 않는다.

CPU 모델은 계산된 모든 source/destination index를 기존 expanded index와 대조하고,
contiguous/permuted/scattered·반복 source·boundary·부분 geometry의 전체 bytes를 검사한다.

단순 vector 대조군도 24개 전체에서 vector를 실행하도록 고정했다. 이전 큰 요청의
baseline fallback을 새 대조군 성능처럼 재사용하지 않는다. 비교 도구는 각 사례에서
reference의 최저값과 baseline·vector의 최고값을 비교해, vector의 regression이
reference의 추가 이득을 부풀리지 못하게 한다. 이는 author 진단이며 실제 점수식이 아니다.

### C. 버퍼 재사용 대기와 호스트 쓰기 완료 대기 분리

버퍼 재사용 전에는 `cp.async.bulk.wait_group.read 1`로 이전 출력이 shared buffer를
읽었는지 확인한다. 커널 끝에서는 full `wait_group 0`로 모든 host write를 완료한다.
따라서 다음 입력을 준비하는 일을 이전 host write의 완료에 불필요하게 묶지 않는다.
CPU ownership 모델은 source capture와 host write를 분리해 store를 늦추고,
read wait 또는 최종 write wait를 생략한 대조군이 실패하는지 검사한다.

근거:

- [NVIDIA PTX bulk wait 명세](https://docs.nvidia.com/cuda/archive/12.8.0/parallel-thread-execution/index.html#data-movement-and-conversion-instructions-cp-async-bulk-wait-group)
- [NVIDIA Register Cache 설명](https://developer.nvidia.com/blog/register-cache-warp-cuda/)
- 기존 로컬 `solution/reference/row_copy.cuh`의 고정 layer 소유권과 주소 hoist도 참고했다.
  그 코드를 TMA의 실제 출력 파이프라인에 연결한 것이며, 새 이론이나 외부 글의
  측정 성능을 이 과제의 실측값으로 주장하지 않는다.

## 4. 측정 Major와 기존 리뷰 요구 유지

고정 25th-percentile 통계는 그대로다. 작은 baseline control 12쌍의 sampling
불확실성이 커서, 4 MiB 이하 192쌍·32 MiB 이하 48쌍·그 이상 12쌍으로 고정했다.
후보와 baseline, 독립 baseline-only control에 같은 payload 정책을 적용한다.
결과를 보고 sample count를 바꾸거나 통과할 때까지 재시도하지 않는다.

±1% per-control, ±0.3% aggregate, 1.5배 지연·20% second-mode 기준은 유지한다.
이 증가는 정밀도 보강이며 host-state episode 제거의 실측 증거는 아니다.
새 receipt는 `trusted-identity-quantile-v4`다. 이전 프로토콜 결과를 재채점하거나
같은 프로토콜의 결과처럼 섞지 않는다. Gen4/representative 표시가 없는 결과는
author qualification에 사용하지 않도록 evidence reader도 보강했다.
최신 원격 문서가 retry marker를 pre-test admission에만 허용하므로, checked work
이후의 control 실패는 `measurement_unstable.json`만 남기고 reward와 retry marker를
쓰지 않는다. 늦게 발생한 `EnvironmentUnsupported`도 자동 재시도를 요청하지 못하도록
main entrypoint에서 막았다. 따라서 측정 뒤 더 유리한 host를 고르는 동작이 없다.

다음은 현재 HEAD와 byte-identical임을 검사했다:

- 원래 24개 case generator와 동일 가중치, 기존 64/128-block reference plan.
- strong 32×128 upstream baseline과 ABI.
- 별도 non-CUDA CPU supervisor, UID/UVM/HMM guard, accepted neutral wake.
- fresh non-answer preparation과 전체 source/output/mapping comparison.
- instruction, target/reward helper, task.toml과 baseline-only solve.sh.

공개 helper의 reward clip 가시성은 기존 QA Note로 남아 있다.
권한 변경으로 숨겼다고 주장하거나 reviewer 승인을 대신 만들지 않았다.

## 5. 최종 로컬 검증과 동결된 소스

- 전체 CPU **144개 통과**, 마지막 대조군·evidence 변경 부분 **26개 추가 검사 통과**.
  두 실행에서 검증한 고유 test는 145개다. 대용량 15개와 generic/partial/duplicate-source
  byte 검사, 이미 처리된 destination/누락 copy 등의 기존 negative 검사 포함.
- H100 SM90 native compilation 통과: register 39, shared memory 24,600 bytes,
  stack 0, spill load/store 0. register cache가 local-memory array가 되지 않았다.
- PTX의 1/2/4/8/16-layer specialized 반복문에서 layer pointer load가 반복문 밖으로
  이동했다. 반복문 내 64-bit global load site 두 개는 조건부 page mapping lookup이다.
- 컴파일된 upstream `.text.writeback` SHA256은
  `0a27d59aa5dad7c2bc5c99e1c4ecfa5d3551045beb00dfceb5295da8ca99ef80`로 동일하다.
- 정적 검사 **25개 통과·차단 0개·기존 경고 1개**. `git diff --check origin/main` 통과.
- 총 24개 task 파일 수정. 저장소 공용 checker나 workflow, PR 본문은 변경하지 않았다.

동결한 candidate header SHA256:
`4cedabd09f84520b1fc29f4cb5736cc3ca1dd7bdff36027190fbc119a63a885d`.

- [최종 패치](/home/ubuntu/anthology/artifacts/TASK-192/final-repair-20261031/final.patch)
- [검증 요약·파일 해시·geometry별 operation count](/home/ubuntu/anthology/artifacts/TASK-192/final-repair-20261031/FINAL_STATUS.json)
- [CPU 전체 로그](/home/ubuntu/anthology/artifacts/TASK-192/final-repair-20261031/validation/cpu-144.log)
- [마지막 변경 부분 검사 로그](/home/ubuntu/anthology/artifacts/TASK-192/final-repair-20261031/validation/comparator-26.log)
- [SM90 컴파일 로그](/home/ubuntu/anthology/artifacts/TASK-192/final-repair-20261031/validation/ptxas.log)
- [정적 검사 원문](/home/ubuntu/anthology/artifacts/TASK-192/final-repair-20261031/validation/static.md)
- [감사 명령과 출력](/home/ubuntu/anthology/artifacts/TASK-192/final-repair-20261031/audit-commands.log)
- [로컬 검증 재현 스크립트](/home/ubuntu/anthology/artifacts/TASK-192/final-repair-20261031/audit_final.py)

실제로 실행한 전체 CPU 검사:

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/tmp/task192-python-deps python3 -B -m unittest discover -s tasks/hicache-page-writeback/solution/author_checks -p 'test_*.py'
```

## 6. 제출까지 남은 절차와 승인 범위

현재 GPU 성능 수치는 모두 이전 소스의 값이다. 이번 변경의 instruction 감소와
CPU 통과만으로 성능 Major 종료나 1.10 달성을 선언하지 않는다.
기존 1.10 목표는 바꾸지 않았으며, 그 attainability 지적도 남아 있다.

추가 원격 실행에는 사용자의 별도 승인이 필요하다. 승인 없이 다음을 실행하지 않는다.

1. 이 패치를 승인받아 commit/push하고, 해당 HEAD의 static/no-op 통과를 확인한다.
2. 동결된 v4에서 fixed vector와 현재 TMA를 공식 `/reference`로 각각 비교한다.
   프로필 선택은 commit 전에 고정하며 실행 결과로 kernel을 선택하지 않는다.
   단계별 profile 전환·복원도 사용자가 승인한 범위 안에서만 한다.
3. 최종 source/target으로 `/run baseline environment=both trials=3`을 실행한다.
   유효한 양 split 6개 결과와 signed identity 편향을 확인한다. missing은 0으로 세지 않는다.
4. reference와 vector의 차이가 각 구현의 host spread보다 충분히 큰지 확인한다.
   현재 1.10 숫자에 맞추기 위해 baseline·가중치·검사 기준을 바꾸지 않는다.
   숫자 목표를 수정해야 한다면 실측 tier와 noise를 근거로 instruction/helper를
   동일하게 맞추고, 그 최종 설정의 baseline·QA를 확인해야 한다.
5. `/review` 결과에서 사람 리뷰와 QA Major/Minor 전체를 대조한다.
   통과 또는 reviewer가 수용한 처리가 확인된 뒤 플랫폼 Ready for Check-in을 재요청한다.
6. 사람 Check-in 승인 뒤 `/calibration`, 결과 검토와 목표 동기화,
   `/run agents=grok-latest,opus,argon trials=4,1,1`의 정식 agent rollout 절차를 따른다.
   현재 bare calibration 기본은 Grok Latest 2회·Opus 1회이며 Astra는 선택 불가다.
   최신 `/run` gate는 성공한 calibration이 아니라 trusted ledger에 publication된
   calibration attempt를 요구한다. Gate가 열린 것과 실험 성공·task 승인 여부는 구분한다.
   Grok valid reward mean <0.7, population variance >0.02를 실제 valid 결과로 확인한다.

이 순서에는 플랫폼 GPU 시간이 필요하다. 이번 로컬 수정으로 이미 지난 제출 기한을
충족했다고 하거나, 실험 결과와 사람 판단 없이 merge가 확정됐다고 안내하지 않는다.
현재 패치는 성능 Major를 직접 겨냥한 하나의 최종 검증 후보이며,
GPU 비교·목표 정당화·QA·사람 승인을 완료한 프로젝트 제출 완료 상태와 구분한다.
