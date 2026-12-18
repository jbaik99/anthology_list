# TASK-192 로컬 수정 및 Check-in 준비 결과

사용자 승인 후 19개 파일을 `07b45221b9736d92b4ed04b423fc5e3773042618`로 commit·push했습니다. PR HEAD 일치, 승인한 파일별 해시 일치, 깨끗한 작업 폴더를 확인했습니다. PR 본문과 플랫폼 상태는 변경하지 않았습니다.

GitHub 정적 검사와 공백 검사는 [41335905523](https://github.com/anthology-research/inference-optimization-1/actions/runs/41335905523)에서 통과했습니다. 자동 no-op은 [41336006866](https://github.com/anthology-research/inference-optimization-1/actions/runs/41336006866)로 접수되고 [41336291142](https://github.com/anthology-research/inference-optimization-1/actions/runs/41336291142)에서 최종 통과했습니다. 동일한 `07b45221b`의 빈 제출물을 예상대로 reward 0.0 / invalid 1로 거부했으며 verifier 실행 시간은 0.6분입니다. 아래 CPU 검증 기록은 `d91561efd`를 기준으로 준비한 동일 패치의 결과입니다.

## 무엇을 바꿨는가

| 항목 | 수정과 근거 |
|---|---|
| 후보 커널의 남은 동기화 비용 | 기존 입력 루프와 주소 캐시를 보존하고, 각 스레드가 자신이 채운 shared 벡터만 출력하도록 바꿨습니다. 24개 중 21개, 대용량 15개 중 12개에서 타일마다 전체 스레드 동기화 두 번을 제거합니다. 넓은 행의 bulk 입력 3개에는 필요한 동기화를 유지합니다. |
| 호스트 조건 불일치 | 세션 시작 전 CUDA에 배정된 장치의 Gen5 x16 링크를 확인합니다. 특정 PCI 주소·VM 여부·측정 성능에 따른 필터는 없습니다. healthcheck 실패 후 제공자가 호스트를 교체하는 동작은 별도 확인된 사실이 아닙니다. |
| 결과 수집을 막은 드라이버 | 공식 580.126.16 소스 패키지와 open 모듈 소스를 비교한 뒤 해당 정확한 버전만 추가했습니다. HMM 차단·알 수 없는 플래그 거부·실제 메모리 접근 검사는 유지합니다. |
| 리뷰 대응 기록 | 최신 d91561efd 실측, 미완료 두 결과, 이전 00:09.0 회귀, reward 출력 규정과 사람 리뷰의 선례를 소스 문서에 함께 정리했습니다. |
| Check-in 설명 | CHECKIN_DESCRIPTION.txt에 실제 구현·측정값·한계를 정리했습니다. PR 댓글과 플랫폼의 정식 Check-in 요청을 구분했습니다. |

커널 변경의 근거는 NVIDIA PTX 12.8의 `cp.async.wait_group` 완료·가시성 규칙입니다. 자신의 복사를 기다린 스레드가 그 바이트만 읽도록 소유권을 맞췄습니다. 타 스레드에 의존하는 bulk 입력에는 기존 장벽을 유지했습니다.

https://docs.nvidia.com/cuda/archive/12.8.0/parallel-thread-execution/index.html#data-movement-and-conversion-instructions-cp-async-wait-group-cp-async-wait-all

## 보존한 것

24개 동일 가중치와 대용량 15개, 강한 starter와 launch, 목표값, 측정 방식·표본 수·판정 임계값을 유지했습니다. 매 호출의 비정답 초기화·전체 바이트 비교·CPU 소유 타이밍 및 참조값·no-copy 음성 대조군도 유지했습니다. 보호 관련 기존 파일 61개가 HEAD와 동일합니다.

baseline의 기계어 SHA256은 계속 `0a27d59aa5dad7c2bc5c99e1c4ecfa5d3551045beb00dfceb5295da8ca99ef80`입니다. 새 커널은 56 registers, shared 32,784 bytes, stack/spill 0입니다. 중간 구현의 47 registers 수치를 최종 결과로 사용하지 않았습니다.

## 검증 자료

- `cpu-tests.log`: 전체 CPU 회귀 검사 185개 통과, 실패·건너뛰기 0개. 325.488초 소요.
- `bytes-final.log`: 실제 제출 helper의 47개 바이트·소유권 시나리오 통과. 모든 원제안서 payload와 독립적인 스레드 진행을 검사하고 네 음성 대조군을 거부했습니다.
- `static.json`, `static.md`: 정적 검사 25개 통과, 차단 0개, 규정상 reward 출력에 관한 경고 1개. AUTHOR_NOTES.md에 근거를 기록했습니다.
- `sm90.log`, `code-sections.json`: SM90 컴파일과 기계어 자원·해시.
- `preservation.json`: 보호 코드 및 컴파일된 소스 일치 확인.
- `driver-58012616/audit.json`: 공식 패키지 SHA, 245개 소스 파일 비교, guard 관련 7개 파일의 일치 기록.
- `proposed-repair.patch`, `patch-manifest.json`: 수정 16개와 새 파일 3개를 포함한 전체 패치. 역적용 검사로 누락 없이 현재 작업 내용을 나타내는지 확인했습니다.

## 성능과 리뷰 상태

기존 d91561efd에서 완료한 Gen5 측정은 1.014119~1.030545배입니다. 1.05배 달성이나 현재 프로토콜에서 단순 벡터화 이상의 성능 차이를 입증한 값으로 바꾸어 쓰지 않았습니다. 입력 bucket 차이가 있으므로 이 범위를 호스트 효과만으로 단정하지 않았습니다.

이번 변경은 실제 동기화 비용을 줄이는 코드입니다. 위 기존 수치를 새 코드의 성능으로 인용하지 않았습니다. baseline 실행은 starter의 정확성과 측정 안정성을 확인하는 절차이며, 새 후보 커널의 성능을 측정하는 절차가 아닙니다. identity 대조군이 통과했다는 이유만으로 후보의 호스트별 편차를 해소했다고 쓰지 않았습니다.

## 다음 외부 작업의 경계

Commit·push와 자동 검사 확인은 사용자 승인에 따라 진행했습니다. baseline·`/reference`·`/review` 명령, 프로필 전환, PR 본문 수정, 플랫폼 Check-in은 실행하지 않았습니다. Probe ZIP을 요청하거나 생성하지 않았습니다.

승인된 게시 단계에서는 새 HEAD의 자동 검사를 확인하고, 필요한 현재 baseline 3 trials와 최신 QA 결과를 확인한 다음 플랫폼 Task의 PR 링크·설명으로 정식 Check-in을 요청합니다. 공개된 결과와 유효한 리뷰 대응을 갖추기 전에 Ready 또는 Major 종료로 표시하지 않습니다. 새 후보의 성능 입증과 starter baseline의 역할을 혼동하지 않습니다.
