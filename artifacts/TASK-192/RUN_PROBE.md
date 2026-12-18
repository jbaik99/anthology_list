# TASK-192 첫 H100 Probe 실행 안내

## 업로드할 파일

같은 폴더의 **hicache-page-writeback-probe.zip** 하나를 업로드하세요.
ZIP을 풀어서 올리지 않습니다. 내부에는 `hicache-page-writeback/task.toml`과
필요한 소스가 들어 있습니다. `.git`, 인증 정보, 로컬 의존성은 포함하지 않습니다.

이 ZIP은 첫 GPU 점검 전용입니다. 정식 PR 제출용 패키지로 사용하지 마세요.
일반 작업 폴더의 baseline 실행 방식은 그대로이며, ZIP 안의 baseline 스크립트만
제출 파일 준비 후 GPU 점검까지 실행하도록 구성했습니다.

## 사이트에서 할 일

1. https://platform.anthologyresearch.ai 에 로그인하고 본인의 **TASK-192
   (hicache-page-writeback)** 작업 페이지를 엽니다.
2. Implementation 단계의 **Baseline probe** 카드를 찾습니다.
3. **hicache-page-writeback-probe.zip**을 업로드합니다.
4. 자동 정적 검사 결과를 확인합니다. 실패가 있으면 실행하지 말고 결과를 전달해 주세요.
   로컬에서는 필수 검사가 통과했고, 필수 출력 파일명 `reward.json`에 관한
   advisory 경고 1개가 있습니다.
5. Use case / 설명에는 아래 문장을 붙여 넣습니다.
6. 화면에서 남은 H100 할당량을 확인하고, 첫 실행 시간을 **0시간 15분**으로 선택합니다.
7. **Run probe**를 누릅니다. 이때 원격 이미지 빌드와 H100 실행이 시작됩니다.
8. 완료 또는 실패 후 카드에서 **Harbor job 전체 결과**를 다운로드하여 이 대화에 첨부합니다.

Use case:

```text
Initial H100 smoke test for TASK-192. Verify image/CUDA compilation, host-memory isolation admission, direct and staged write-back correctness, and rejection of no-copy and stale-answer controls. Diagnostic subset only; no agent rollout or formal baseline calibration.
```

Probe 카드가 없거나 Implementation 상태가 아니라면 Run 명령을 추측해서 입력하지
말고 현재 페이지에 보이는 상태와 안내 문구를 알려 주세요. ZIP 업로드 Probe에는
GitHub Commit, Push, PR이 필요하지 않습니다.

## 이번 실행에서 확인하는 것

- Docker 이미지의 trusted worker 빌드 및 실제 제출 CUDA 소스 컴파일.
- H100 및 host-memory 접근 조건 확인. 현재 구현이 지원하지 않는 HMM/ATS
  조건이면 중단하고 `pageable_access`, `host_page_tables` 등 진단을 남깁니다.
- direct 복사 4개 경우: 빈 요청, 경계 페이지, 여러 경계 페이지, 흩어진 페이지.
- staged 복사 3개 경우: 일부 chunk, 두 scratch slot 재사용, 큰 geometry.
- `no_copy`, `already_there`가 실제 출력 불일치로 거부되는지 확인.

모든 호출 전에 목적지 내용을 새로 준비하고, 호출 후 CPU 기준 결과와 비교합니다.
내부 진단 예산은 10분입니다. 이미지 준비나 제공자 지연 때문에 플랫폼 실행이
완료되지 않을 수도 있으므로 실패 시에도 전체 로그가 필요합니다.

## 결과 위치와 다음 판단

실행 로그에서 `HICACHE_PROBE_STAGE`와 `HICACHE_PROBE_RESULT`를 찾을 수 있습니다.
스크립트가 시작됐다면 상세 보고서와 로그는 `/logs/agent/hicache-probe/`에,
보고서와 주요 로그는 캡처된 `/workspace/submission/summary.md`에도 기록됩니다.
이미지 빌드 단계에서 실패하면 이 보고서는 없으므로 Harbor job의 빌드 로그를 봐야 합니다.

스크립트의 최종 `status`가 `passed`이고 9개 점검이 모두 기록됐는지 확인합니다.
이 성공은 짧은 진단 통과를 뜻합니다. 전체 public/protected 검증, 정식 baseline
calibration, 성능 목표 1.20x 달성 또는 충분한 최적화 여지를 증명하지 않습니다.

결과를 받은 뒤 빌드·환경·정확성 문제를 먼저 수정하고, 이후 전체 검증과 성능 측정을
준비합니다. Commit·Push·Draft PR 및 정식 실행은 별도 승인 후 진행합니다.

## 현재 로컬 검증

- CPU 테스트 17개 통과, 건너뛴 테스트 없음.
- 소스 정적 검사 25개 통과, 필수 실패 0개, advisory 경고 1개.
- Python/JSON/shell 문법 확인 완료. CUDA/Docker 빌드와 GPU 실행은 하지 않았습니다.
- `hicache-page-writeback-probe.manifest.json`에 파일별 해시와 ZIP SHA-256을 기록합니다.

공식 업로드 절차:
https://github.com/anthology-research/inference-optimization-1/blob/main/docs/TASK_REQUIREMENTS.md#baseline-calibration
