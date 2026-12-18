# TASK-192 복구 준비 상태

최신 26ca10c0 실행은 복사 커널이 실행되기 전에 HMM 환경 검사에서 중단됐습니다.
이전 호환 노드를 다시 배정받는 데 의존하지 않도록 실행 프로세스에 한정한
UVM 메모리 보호를 구현했습니다. Anthology PR #165의 보호 코드를 적용했고,
NVIDIA의 해당 버전별 소스에서 접근 차단 플래그 차이도 확인했습니다.

## 준비한 변경

- CUDA를 불러오기 전에 보호 장치를 설치하는 실행부와 독립 GPU 작업 라이브러리.
- 스택/힙/일반 mmap 읽기·쓰기 차단 6개, 정상 mapped-host 접근 전후 2개 사전 검사.
- 실행 전 환경 미지원만 공식 environment_unsupported.json으로 분류.
- 모든 출력을 검사하는 워밍업 2쌍 추가. 워밍업은 성능 집계에서 제외.
- 한 번의 실행에서 오류 대조군, 동일 커널 측정 오차, 기본 튜닝/복사 방식,
  전체 개발 케이스의 정확성 자료를 모으는 통합 진단 스크립트.

## 확인한 것과 남은 것

Python CPU 테스트 32개 통과. 저장소 검사 25개 통과, 기존 안내 경고 1개,
차단 오류 없음. Python/JSON/shell 구문과 bootstrap C++ 구문 검사 통과.

사용자가 CPU 빌드와 검증 도구 설치를 허용했습니다. 실제 bootstrap,
worker.so, guard-test를 GCC 11.4로 x86_64 교차 컴파일했고 모두 통과했습니다.
CUDA 12.8.93로 baseline/staged/combined/negative 모듈과 admission PTX의
SM90 컴파일·조립도 통과했습니다. 빌드 기록은 cpu-build/에 있습니다.
네이티브 seccomp 실행, GPU 메모리 차단·복사, Docker 이미지 전체 빌드는
아직 확인하지 않았습니다. x86 가상환경 실행은 진행하지 않습니다.

기존 GPU 결과는 이전 실행부에 대한 증거입니다. 새 코드의 성공이나 최종
성능 목표를 입증하지 않습니다. 일반적인 최적화 이후에도 개선 여지가 남는지,
최종 reference와 target, 별도 verifier, 정식 baseline/rollout 검증은 남아 있습니다.

## 다음 실행 순서

회사 절차와 횟수 제한을 재확인해 추가 Probe 업로드 경로를 중단했습니다.
정상 task 패키지, Draft PR 본문, 단계별 명령은 ../submission-handoff/에 있습니다.
권고 순서는 Draft PR → 자동 static/no-op → 정식 baseline 명령 한 번 →
/review 및 finding 처리 → GitHub Ready for review와 플랫폼 Check-in입니다.
Reference 완성은 Draft PR 이전 요건이 아니며, 최종 rollout 이후 sign-off 전에
검증할 수 있습니다. Headroom 미입증은 여전히 Check-in 전에 해결할 사항입니다.

commit, push, PR, 추가 GPU 실행, support 메시지 전송은 하지 않았습니다.
source-changes.diff와 source-sha256.json은 이 폴더를 처음 만든 시점의 기록입니다.
최신 배포 소스 식별자는 ../submission-handoff/source-manifest.json을 따릅니다.
