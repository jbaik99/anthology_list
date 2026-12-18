# TASK-192 현재 수정본 인계

기준 commit: 352241a1a593121de2b970dc6eab18a47a4d9dff.
로컬 수정·검증만 완료했다. Stage, commit, push, PR 수정·댓글, GPU 실행은 하지 않았다.

## 완료한 수정과 근거

- 대용량: page-fused의 반복적인 저하에 대응해 기존 upstream 소스와 32×128 실행 설정을 사용한다. 페이지 수 1~4는 이전 page-fused 128×256, 0 또는 5 이상은 upstream이다. L/D·매핑·평가 구분·실행 시간에 따라 선택하지 않는다.
- 소형: 커널 소스와 실행 설정을 유지했다. 이전 로컬 빌드의 SM90 기계어와 바이트 단위로 일치한다. 대용량 fallback 기계어도 baseline 단독 빌드와 일치한다. 새 GPU 측정 결과라는 뜻은 아니다.
- 드라이버: trial 1을 중단시킨 proprietary 610.43.02를 공식 NVIDIA 패키지의 체크섬과 UVM ABI/access 차단 경로를 확인한 뒤 정확히 그 버전에 한해 지원한다. 실제 GPU 접근 차단 검사와 나머지 보호 장치는 유지했다.
- CPU 테스트 101개 통과. CUDA 컴파일 통과. 정적 검사 25 PASS / 기존 advisory 1 / FAIL 0. HEAD 및 PR merge base 기준 whitespace 검사 통과.

## Commit / push

현재 수정본은 commit할 수 있도록 준비돼 있다. 검토할 파일은 저장소의 `git status --short`에 표시되는 TASK-192 파일 14개다. 이 디렉터리의 문서·컴파일 결과는 저장소 바깥의 인계 자료다.

Commit 메시지:

```text
fix(hicache): audit proprietary 610 driver and restore large-copy baseline
```

전체 메시지는 `COMMIT_MESSAGE.txt`, PR 본문 교체안은 `PR_DESCRIPTION.md`다. PR 기존 본문에는 아직 1.20 목표·5회 측정·32개 CPU 테스트가 적혀 있어 현재 코드와 맞지 않는다. 교체안은 저장소 PR 템플릿의 모든 제목을 유지했다.

## 다음 실행 순서

1. 수정본 commit/push, PR 본문 교체.
2. 해당 commit의 자동 static/no-op 통과 확인.
3. PR에 아래 명령으로 현재 범위의 필수 baseline을 시작한다.

```text
/run baseline environment=both trials=3
```

4. 3회 × validation/test, 총 6개가 모두 정상 종료했는지, invalid=0인지, identity reward와 raw speedup 변동이 허용 가능한지 확인한다. 봇의 baseline 통계 commit을 로컬에도 반영한다.
5. Draft 상태에서 아래 명령으로 최신 baseline 및 reference 증거를 포함한 QA를 요청한다.

```text
/review
```

`/review` 자체는 baseline 완료 전 Draft에서도 요청 가능하다. 다만 그 결과가 baseline을 대신하지 않으며, 필수 증거가 추가되면 이를 포함해 최종 QA를 확인해야 한다.

6. 지적을 수정하거나 근거로 해명한 뒤 GitHub에서 Ready for Review로 전환하고, Anthology TASK-192 페이지에도 PR 링크와 설명을 제출한다. GitHub 전환만으로 플랫폼 제출이 끝나지 않는다.

`/reference`는 기준 성능 측정이 아니라 reference 검증이다. 수정된 package의 재검증은 여전히 필요하지만, 가이드상 Final Sign-off의 별도 요구사항이며 Draft QA를 요청하기 전에 반복 실행해야 한다는 규정은 없다. 이전 네 개의 결과를 새 package의 여섯 개 성공으로 취급하면 안 된다.

## 현재 해결했다고 말할 수 없는 항목

현재 점수는 이미 소형 24개로 계산되고, 대용량 15개는 정확성·성능 저하를 별도로 기록한다. 따라서 대용량 baseline fallback은 채점 계약 안에서 유효하다. 그러나 소형 중심으로 바꾼 범위의 승인과 지속적인 최적화 여지에 대한 Major는 별개다.

최근 실제 소형 성능은 1.04689~1.06327x이고, 한 결과는 목표 1.05 미만이었다. 단순 vector control보다 더 개선됐다는 동일 호스트 비교와 identity reward <0.01은 아직 입증되지 않았다. 이번 수정은 이 지적의 해결을 보장하지 않는다. 최신 측정과 수정 근거는 저장소 `solution/REFERENCE_RESULTS.md`에 모두 기록했다.

공식 baseline은 환경당 solution+evaluation에 최대 2시간, 이미지 준비·수집은 별도다. 마감 안에 반드시 끝난다고 보장할 수 없으므로 이제 새 최적화 실험보다 이 필수 실행과 QA 제출을 우선해야 한다.
