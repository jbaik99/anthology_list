# TASK-192 최신 결과와 전체 제출 절차

## 확인한 원본

- PR #297 HEAD: `07b45221b9736d92b4ed04b423fc5e3773042618`.
- Reference 결과: https://github.com/anthology-research/inference-optimization-1/actions/runs/41347146352
- Artifact 13099782816, SHA256 `6962fd5e246230ee2b73097100789b799c1558854a4c6b0abc8b4d560b5379c7`.
- CONTRIBUTING.md blob: `600bf89c531580e9a0a1035a152651c0bcdf0156`.
- TASK_REQUIREMENTS.md blob: `963fa0907ba1e4c84c84c47b1f4a8e02e6fe9895`.

## 이번 reference의 실제 결과

| 평가 | Speedup | Reward | 결과 |
|---|---:|---:|---|
| Validation 1 | 없음 | 없음 | 새 healthcheck에서 종료 |
| Test 1 | 없음 | 없음 | Validation 1 실패 후 미시작 |
| Validation 2 | 1.0218750478 | 0.4375009551 | 유효 |
| Test 2 | 없음 | 없음 | 새 healthcheck에서 종료 |
| Validation 3 | 1.0252619044 | 0.5052380878 | 유효 |
| Test 3 | 1.0329291039 | 0.6585820778 | 유효 |

완료한 3개 모두 원제안서 24개 동일 가중치, 대용량 15개, 전체 정확성 검사, identity 대조군 14개를 통과했습니다. 각각 24개 모두 speedup이 1보다 큽니다. 소스 해시 `28c4f96ea192162e1ce6d09445789d69d374ab923afdcfc300212629af88a6ab`가 제출한 코드와 일치합니다.

측정 프로토콜은 `0a8a645b9fb63e6b188e2ee1586526d47d36bfab3d4f3e22f6dc5b98ce233d5a`로 d91561efd와 같습니다. 로컬 Python 3.10과 컨테이너 Python 3.12의 AST `type_params` 차이를 반영해 비교했으며, 프로토콜의 모든 필드와 원본 파일 해시가 일치합니다. 분석 도구의 최초 Python 버전 차이를 측정 오류로 취급하지 않았습니다.

완료 3개에서 대용량 15개의 기하평균 speedup은 각각 1.0138391679, 1.0132915674, 1.0287868557입니다. 전체 개선은 약 2.19–3.29%이고, 6개 정상 완료나 reference reward 1 달성을 입증하는 결과는 아닙니다. Grok rollout의 평균·분산을 판단하는 자료도 아닙니다.

실패한 두 평가에는 각각 sandbox ID가 1개만 남았습니다. 동일한 healthcheck가 3번 rc=1로 실패한 뒤 `HealthcheckError`로 종료됐습니다. 출력된 구체적 거절 사유는 아카이브에 보존되지 않았으므로 Gen4나 특정 CUDA 오류가 원인이라고 단정하지 않았습니다. 이 healthcheck는 이번 수정에서 추가한 코드입니다.

## 지금 필요한 수정 경로

현재 강제 healthcheck가 부적합 환경을 정상적인 pre-test admission 처리로 넘기지 못하고 평가를 중단시킨 문제부터 고쳐야 합니다. protected timing의 Gen5 x16 요구, HMM 보호, 매 호출 초기화, 전체 바이트 비교와 대조군은 유지해야 합니다.

검토할 구체적 변경은 healthcheck의 책임을 설치 상태 확인으로 되돌리고, 링크 검사를 양쪽 trusted evaluator의 기존 pre-test admission으로 통일하는 것입니다. 부적합 환경은 이미 존재하는 `EnvironmentUnsupported` 및 `environment_unsupported.json` 경로로 처리해 점수를 만들지 않고 거절 사유를 보존합니다. 이 방식은 세션 시작 전 호스트 교체를 보장한다는 주장과 구분해야 하며, agent의 비대표 호스트 문제에 대한 리뷰 대응도 따로 설명해야 합니다. 현재 코드에 이 변경을 적용하거나 commit·push하지 않았습니다.

healthcheck 수정만으로 성능 headroom Major가 종료되는 것은 아닙니다. 현재 입증한 2.19–3.29% 개선, 완료한 모든 케이스의 양의 개선, 남은 호스트·표본 한계를 함께 제시해야 합니다. 목표를 낮추거나 특정 사례를 제외해 해결한 것으로 표시하지 않습니다.

## Check-in과 Final Sign-off의 전체 순서

1. 구현 검증: static·no-op 통과, `/run baseline environment=both trials=3`의 6개 유효 결과와 near-zero reward, 최신 `/review` 완료 및 모든 지적의 수정 또는 유효한 근거 제시.
2. 플랫폼 Ready for Check-in: PR 링크와 현재 상태 설명으로 사람 리뷰를 요청하고 승인을 받습니다. 이는 프로젝트 완료가 아닙니다.
3. 사람 Check-in 승인 후 `/calibration`: 기본 Grok 2회·Opus 1회·Argon 1회입니다. 유효 결과와 trajectory를 검토하고, 문서에 따라 실측을 근거로 최종 목표와 구현을 확정합니다. `/run`에는 PR ledger에 기록된 calibration 시도가 선행해야 합니다.
4. 최종 HEAD에서 `/run agents=grok-latest,opus,argon trials=4,1,1`: Grok 4개·Opus 1개·Gemini 4 Argon 1개가 같은 최종 코드에서 정상 완료해야 합니다. Grok 평균 reward는 0.7 이하, 모분산은 0.02 초과여야 하며 rollout 후 QA도 통과해야 합니다. baseline·reference 결과는 이 6개 agent rollout을 대체하지 못합니다. Astra는 현재 선택할 수 없습니다.
5. 최종 reference 6개가 오류 없이 near-1 reward를 보이고 baseline·agent rollout·QA 요건을 충족한 뒤, 플랫폼의 Submit for sign-off로 최종 사람 리뷰를 요청합니다.

같은 HEAD의 Grok 4개와 frontier 2개 조건은 새 Slack 공지만의 요구가 아닙니다. 최신 Contribution Guide의 Step 8 및 Final Sign-off 체크리스트에 이미 있습니다. Check-in 이후 절차를 생략한 설명은 불완전했습니다.

관련 문서:
- https://github.com/anthology-research/inference-optimization-1/blob/main/CONTRIBUTING.md#L333
- https://github.com/anthology-research/inference-optimization-1/blob/main/CONTRIBUTING.md#L379
- https://github.com/anthology-research/inference-optimization-1/blob/main/CONTRIBUTING.md#L401
- https://github.com/anthology-research/inference-optimization-1/blob/main/CONTRIBUTING.md#L445
- https://github.com/anthology-research/inference-optimization-1/blob/main/docs/TASK_REQUIREMENTS.md#L650

## 실행과 승인 상태

승인한 `/reference` 한 번만 요청했습니다. 정상 완료 조건이 충족되지 않아 후속 baseline과 `/review`는 아직 실행하지 않았습니다. PR 댓글에서 agent용 `/calibration` 또는 4+1+1 `/run`의 완료 기록은 확인되지 않았습니다. 플랫폼 내부 ledger 전체를 조회한 것은 아닙니다.

추가 reference, 프로필 전환, Probe ZIP, 코드 변경, PR 본문 수정, 플랫폼 제출 또는 최종 agent rollouts는 이 확인 작업에서 실행하지 않았습니다. 위 보고서는 로컬 저자용 자료이며, PR·플랫폼에 게시하지 않았습니다.
