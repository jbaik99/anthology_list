# TASK-192 로컬 통합 수정 결과

19개 파일의 수정 사항을 실제 저장소 작업 폴더에 적용했다. 기준 HEAD는
8817daae248d5c66f42508ff8650ce6d1317ce1e이며 아직 커밋·푸시하지 않았다.
새 GPU 명령·PR 본문 변경·플랫폼 상태 변경도 없다.

## 반영한 수정

- RUN/LINK_RUN에서 두 작업 스트림의 완료를 먼저 조회하고 기존 최종 context
  동기화를 수행한다. 최종 동기화와 오류 처리는 외부 CPU 측정 구간 안에 남는다.
- 실제 CUDA context scheduling flag를 시작 시 기록하고 saved diagnostics에도
  남긴다. 설정 값으로 호스트를 선별하거나 새 admission gate를 만들지 않는다.
- 원래 실패했던 192쌍의 원시 trusted-control 표본을 회귀 fixture로 보존했다.
  각 슬롯의 42/192 지연 호출은 기존 기준에서 계속 거부된다. 기준 완화·가짜
  zero reward·실패 후 호스트 재선택으로 통과시키지 않는다.
- 최신 사람 리뷰와 QA 전체의 대응·근거·남은 판단을 canonical author 문서에
  맞췄다. 원제안서 03절의 좁은 headroom 결과를 사람 심사에 보고하는 경로와
  실패 없는 baseline/최신 QA가 선행해야 한다는 조건을 함께 명시했다.
- 기존 실측 kernel과 plan을 보존했다. private-register 성능 후보나 scheduler
  observation 실험은 선택하지 않았다.

## 검증 결과

| 확인 | 결과 |
|---|---|
| 관련 CPU 회귀 검사 | 100개 통과, failure/error/skip 0 |
| Reference 패키징 검사 | 4개 통과, failure/error/skip 0 |
| 실제 변경 worker의 native shared library 컴파일·링크 | 통과, GPU/driver 실행 없음 |
| 정적 검사 | 25 PASS, 기존 reward 출력 계약 관련 WARNING 1 |
| 공백 및 새 파일 EOF 검사 | 통과 |
| 양쪽 runtime source/receipt | 동일 |
| 외부 supervisor AST | diagnostics parser 외에는 기존 코드와 동일 |
| 원제안서 matrix | 24개 동일 가중치, 대용량 15개 유지 |
| Baseline compiler-input SHA256 | caddf957add38277d5492d8597148b45c75ed14a40afe027e72960f9ad1e9d22, 기존과 동일 |
| Reference compiler-input SHA256 | 28c4f96ea192162e1ce6d09445789d69d374ab923afdcfc300212629af88a6ab, 기존과 동일 |
| 새 v9 protocol SHA256 | 4b9948d9a0298ad4a4f16e16cea6238ca4a7c2594f56b9d9c0d3ceee722b5186 |

Python 3.12 AST normalization은 기존 공식 v8 hash와 먼저 일치하는지 확인한
후 새 식별자를 계산했다. 새 source/protocol을 과거 데이터와 섞지 않는다.

전체 hosted image/GPU 실행은 수행하지 않았다. 현재 로컬은 ARM이고 기존
UVM bootstrap은 native Linux x86_64 전용이다. 그 보호 조건은 그대로이며
우회하거나 x86 환경을 새로 만들지 않았다.

## 원격 검증과 사람 심사에 남길 내용

기존 v8 baseline은 여전히 다섯 결과 정상·Test 3 중단이다. CPU 검사나
새 코드가 그 실행을 소급해 성공으로 바꾸지 않는다. 새 코드의 지연 제거는
정식 baseline 양쪽 3회, 총 여섯 정상 결과에서 확인해야 한다.

기존 reference의 세 완료 결과는 2.19–3.29% 개선을 보였지만 v8의 부분
결과다. Simple-vector 대비 격차, 충분한 지속적 headroom 및 후보의 호스트별
일관성은 그 수치만으로 해결했다고 주장하지 않는다. 이 한계를 공개하고
사람의 원래 범위 적합성 판단을 요청하는 것이 합의한 Check-in 방향이다.

다음 외부 실행은 별도 승인 대상이다: commit/push, 자동 static/no-op,
baseline both 3 trials 한 번, 여섯 결과 정상 확인 후 /review 한 번과 결과 확인.
/reference·프로필 전환·Probe ZIP·추가 비교/재시도는 포함하지 않는다.
PR_BODY_DRAFT.md는 공식 템플릿의 7개 제목을 유지한 미게시 초안이다.
CHECKIN_NOTES_DRAFT.ko.md도 필수 결과를 채우기 전에는 제출용으로 쓰지 않는다.
