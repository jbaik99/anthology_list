# Healthcheck 실패 경로 수정안

현재 PR `07b45221b`를 보존한 채 임시 복사본에서 12개 파일 수정안을 준비했습니다. 실제 브랜치에는 적용·commit·push하지 않았고 GPU 명령도 추가로 실행하지 않았습니다.

## 실패 근거

공식 reference 결과 41347146352에서 Validation 1과 Test 2가 `setup_check.py` healthcheck의 rc=1로 종료됐습니다. 각각 sandbox 하나에서 같은 검사를 세 번 실행한 뒤 `HealthcheckError`가 발생했습니다. Validation 1 실패에 연결된 Test 1도 시작하지 못했습니다. 구체적인 stderr 거절 사유는 보존되지 않아 특정 링크 속도나 CUDA 오류로 단정하지 않았습니다.

완료한 세 평가는 실제 제출 소스의 해시가 일치하며, 24개 전부 개선했고 정확성·identity 대조군 14개를 통과했습니다. 전체 speedup은 1.021875, 1.025262, 1.032929배입니다. 이 부분 결과를 6개 정상 완료 또는 performance headroom Major 종료로 표시하지 않았습니다.

## 수정 내용

1. `setup_check.py`에서 CUDA 초기화·PCI 주소 조회·sysfs 링크 조회를 제거했습니다. 설치된 worker의 존재·실행 권한과 ABI 파일만 확인합니다. 실제 파일 설치 문제는 `setup_error`로 계속 실패시킵니다.
2. 공개 검증기의 Gen4 경고 후 계속 실행하던 동작을 없앴습니다. 양쪽 검증기가 동일한 guarded preflight에서 Gen5 x16을 요구합니다. 특정 PCI 주소나 VM 종류를 고르는 필터는 없습니다.
3. 하드웨어 거절은 기존 `EnvironmentUnsupported` 처리로 들어갑니다. 실제 두 이미지의 main 함수를 검사해, 후보를 컴파일하기 전에 `environment_unsupported.json`과 `details.json`에 사유를 보존하고 reward·quick 결과를 남기지 않는 것을 확인했습니다.
4. 기존 평가 파일 두 복사본이 byte-identical인지 검사하도록 회귀 검사를 강화했습니다. 스레드·메모리 격리, 매 호출 초기화, 전체 byte oracle, 대조군, 측정 정책은 수정하지 않았습니다.
5. 현재의 부분 실측 결과와 Check-in 이후 `/calibration` 및 같은 HEAD의 Grok 4회·Opus 1회·Argon 1회·최종 reference·Sign-off 절차를 저자 문서에 기록했습니다.

이 방식은 평가 시작 전의 부적합 환경 처리입니다. 에이전트 세션 시작 전 새 호스트를 보장하는 것과 구분해야 합니다. 원래 healthcheck가 호스트 교체로 이어진다고 가정했던 부분은 실제 실패를 근거로 리뷰에 설명해야 합니다. 공식 문서는 pre-test `environment_unsupported.json`에 대한 새 환경 처리를 설명하지만, 이번 CPU 검사가 실제 제공자의 호스트 교체까지 실행한 것은 아닙니다.

## 검증 완료

- 관련 CPU 검사 54개 통과, 실패·건너뛰기 없음.
- 양쪽 실제 main/report 경로에서 Gen4 거절 → 이유 보존 → reward 없음 → 후보 컴파일 없음 확인.
- 시작 파일 검사에 CUDA·PCIe 접근이 없음을 CPU 대역으로 확인.
- 전체 정적 검사 25개 통과, 차단 0개. 남은 경고 1개는 규정상 필요한 reward 출력이며 기존 리뷰 대응 근거를 유지했습니다.
- 현재 브랜치에 대한 패치 적용 검사 및 공백 검사 통과.
- 커널, 실행 plan/profile, 강한 baseline, reward writer와 목표, 24개 가중치 및 대용량 15개 유지.
- 측정 프로토콜 SHA256은 수정 전후 모두 `0a8a645b9fb63e6b188e2ee1586526d47d36bfab3d4f3e22f6dc5b98ce233d5a`로 동일.

검사 기록: `cpu-tests.log`, `static.json`, `static.md`, `manifest.json`.
검토할 전체 수정: `proposed-healthcheck-repair.patch`.

## 승인 후 진행 범위

이 수정안을 적용·commit·push하고 새 HEAD의 자동 검사를 확인한 뒤, baseline both 3 trials 한 번과 정상 완료 시 `/review` 한 번을 진행하는 것이 다음 단계입니다. 새로운 `/reference`, 프로필 전환, Probe ZIP, 추가 재시도, PR 본문 변경, 플랫폼 제출은 이 수정안에 포함하지 않았습니다.

이번 패치는 시작 오류 및 부적합 환경 처리 수정입니다. 커널의 입증된 성능 개선 폭을 바꾸지 않으며, final reference near-1과 최종 6개 agent rollout 요건을 대신하지 않습니다.
