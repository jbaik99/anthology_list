# TASK-192 다음 실행

현재 상태: 로컬 준비 완료. Commit, push, GitHub 실행 요청은 하지 않았다.

## 실패 원인과 수정 범위

플랫폼 probe 5c2b75a9는 실행 사용자에서 /sys/module/nvidia/version을
읽지 못해 memory-admission에서 종료됐다. 성능 측정 결과는 없다.
기존 로그에는 errno가 없어 파일 부재와 접근 거부를 구분할 수 없다.
610.57.04는 이미 지원 목록에 있으므로 버전 추가나 guard 우회로 해결하지 않는다.

기존 baseline 성공 기록이 있는 GitHub 경로로 다음 진단을 요청한다.
새 호스트의 호환성을 보장하는 것은 아니다.

- baseline.sh는 기존 starter를 제출한다.
- 임시 solution.env 설정으로 solve.sh가 3300초 한도의 비교 측정을 실행한다.
- root와 UID 2000의 시스템 파일 접근 결과 및 errno를 각각 보존한다.
- guard 통과 후 30개 비교 구성, 강한 단순 구현과 최적화 구현, 정확성 및
  측정 잡음을 확인한다. 예산 내 미완료 시 완료로 처리하지 않는다.
- 환경 미지원은 별도 상태와 종료 코드 78로 기록한다.

## 승인 후 순서

1. 원격 PR의 bot 통계 변경을 확인·통합하고 준비된 변경을 commit/push한다.
2. Draft PR #297의 push 정적 검사 통과를 확인한다.
3. PR에 정확히 한 번 다음 명령을 요청한다.

   `/run baseline environment=starter trials=1`

4. qualification.json의 환경 검사, 완료 여부, 원시 측정과 정확성 결과를
   확인한다. 실패하거나 미완료면 자동 재실행하지 않고 근거와 필요한 조치를 보고한다.
5. 첫 실행 성공만으로 최종 성능 입증을 선언하지 않는다. Reviewer가 요청한
   다른 호스트 계열에서 동일한 구성을 확인하는 추가 측정은 결과 검토 후 결정한다.
6. 측정에 근거해 baseline과 목표를 확정하고 임시 solution.env 설정을 제거한다.
   이후 별도 승인된 commit/push 및 정식 baseline 양쪽 환경 3회 검증을 진행한다.
   이 진단 1회는 정식 baseline 완료나 Ready for Review 완료를 뜻하지 않는다.

권장 commit 제목:
`Improve HiCache measurement and add hosted optimization qualification`

## 로컬 검증

- CPU 테스트 55개 통과, 7.925초.
- 저장소 정적 검사 25 PASS, 1 WARN, 0 FAIL.
- 경고는 evaluate.py의 필수 reward 출력 관련이며 AUTHOR_NOTES에 설명했다.
- GPU 실행과 성능 향상은 아직 검증하지 않았다.
