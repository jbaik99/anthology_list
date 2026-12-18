# TASK-192: 전송 최적화 구현 및 다음 측정

현재 상태: 로컬 구현·검증 완료. 새 코드의 GPU 성능은 아직 미측정.
기준 HEAD는 `83679cd3d2d736173336b7fc0d7b43855cb3fa38`이며, 이번 변경은 commit/push하지 않았습니다.

## 실제 성능 변경

- `copy_2d`: 각 레이어의 데이터를 목적지 stride에 맞춰 직접 복사하여 명시적인 gather와 scratch 재복사를 제거합니다.
- `gather_sorted_tiles`: 요청 전체를 목적지 순서로 재배열한 뒤 청크를 나눠, 이어지는 목적지들을 합칩니다. GPU에서는 128개 페이지를 네 개의 32비트 비트 집합으로 처리하며 추가 할당·launch·H2D 전송 없이 원래 source 매핑을 찾습니다.
- 페이지/레이어 타일 gather, 16/64/128 MiB 단위 청크 정책, CUDA overlap hint를 비교합니다. 모든 후보는 `rules: []`인 단일 정책입니다.
- CPU 계산상 1GiB 입력의 전송 descriptor 수는 contiguous 16→16, permuted 평균 126.1→16, scattered 평균 126.7→71.6입니다(각 20개 매핑, 동일 청크 크기). 이 수치는 GPU 속도 향상이 아닙니다. 원자료는 `descriptor-model.json`입니다.

## 다음 GPU 실행에서 한꺼번에 확인할 것

1. 메모리 격리 및 5개 negative control.
2. 전체 24개 조건에서 후보 7개를 비교. 각 후보 warmup 1쌍, 측정 2쌍(실행 순서 균형).
3. 전체 조건에서 사용할 단일 후보와 가장 빠른 단순 구현을 선택하고 소스·plan 고정. 하나라도 0.98배 미만이면 선택에서 제외.
4. 별도 입력으로 전체 24개 조건 재검증: warmup 1쌍, 측정 4쌍. 동일 모듈 대조, 각 조건의 속도와 최악값, 전체 기하평균, 단순 구현 대비 추가 이득을 보고.
5. 추가 형상 3개, 정확성 경계 검사 35개, 같은 노드의 순수 D2H 전송 비교 8개.

80분은 author 실험의 상한입니다. 이미지 준비와 이후 플랫폼 starter 검증은 별도입니다. 과거 측정으로 주요 24개 비교 구간만 약 36~44분이며, 준비·추가 형상·검사 등은 포함되지 않은 추정입니다(`forecast.json`).

`qualified`는 이 노드에서의 author 기준 충족입니다. `target_not_established`, `headroom_not_established`, `incomplete_budget`, `failed`는 성공이 아닙니다. 목표와 판정 수치는 instruction/reward를 낮춰 맞추지 않습니다. 타깃 1.20배는 그대로입니다.

## 사용자 승인 후 올릴 변경

새 구현 파일과 검증 도구는 모두 `tasks/hicache-page-writeback/` 안에 있습니다. 현재 PR에는 이 로컬 변경이 없습니다.

커밋 메시지:

```text
Add ordered HiCache transfers and full-workload qualification
```

승인 후 commit/push하고 해당 커밋의 static/no-op 통과를 확인한 뒤, PR #297에서 한 번 실행합니다:

```text
/run baseline environment=starter trials=1
```

`task.toml`의 `HICACHE_AUTHOR_TRANSFER=1`이 이번 측정 묶음을 선택합니다. 기존 3개 조건만 비교하는 research screen을 반복하지 않습니다.

확인할 결과는 보존된 `submission/author_results/transfer-report.json`, `selected-plans.json`, `selected-kernels.cu`입니다. `summary.md`에도 판정 요약이 있습니다. PR의 후속 baseline reward는 제출된 기존 starter의 값이며 후보 성능이 아닙니다.

성능 확인 이후 임시 환경변수를 제거하고 최종 baseline을 확정한 다음, 승인받아 올린 최종 커밋에서 `/run baseline environment=both trials=3`을 실행합니다. 그 후 Ready for Review → 리뷰어 승인 → `/calibration` → 에이전트 rollout 순서입니다. 현재 상태를 성능 완료나 프로젝트 완료로 보고하지 않습니다.
