# 리뷰 대응 작업 결과

현재 PR 8817daae2는 그대로 유지했다. 추가 GPU 명령, commit·push, PR 본문 및 플랫폼 상태 변경은 없다.

## 성능 코드

기존 타일 분배·layer/page 주소 재사용·coalesced host store를 유지하면서, 동일 스레드가 쓰고 읽던 shared memory를 두 개의 private 레지스터 버퍼로 바꾼 소스를 만들었다. 기존 24개 중 21개(대용량 12개 포함)에 적용한다. 나머지 D=2048 3개는 기존 bulk 입력과 두 CTA barrier를 유지한다. 단일 profile은 유지하고 입력 D 값만으로 두 entry를 선택한다. 특정 mapping, host, 시간, 정답이나 이전 출력에 따른 선택은 없다.

CPU의 독립 전체 바이트 oracle로 24개 원래 case와 generic·empty·repeated source·전체 pool·잘못된 block 분할·다른 thread 수 fallback 등을 포함한 49개 시나리오가 통과했다. CPU/패키징/측정 보호 회귀 검사 74개도 통과했다. CPU 검증은 CUDA/PTX의 실제 실행이나 GPU 성능 측정이 아니다.

SM90 컴파일: 새 entry는 121 registers, shared 0B, stack/spill 0B, code 26,624B다. 기존 entry는 56 registers, shared 32,784B, code 47,872B다. 기존 bulk와 starter의 machine code SHA-256은 그대로다. 레지스터 증가가 실제 GPU 처리량에 불리할 수 있으므로, 이 수치를 속도 향상으로 해석하지 않는다. 이 새 후보 자체로 단순 vectorization 대비 격차나 충분한 headroom이 입증된 것은 아니다.

## 측정 편차 대응

기존 중단 기준은 모두 그대로다. CPU supervisor의 실제 CPU 사용·context switch와 worker scheduler의 실행·대기 시간을 별도 진단 필드로 기록하는 코드를 만들었다. 점수는 기존 외부 wall clock만 사용한다. Worker scheduler 구간은 ARM/wake까지 포함한다고 명시했으며 GPU kernel 시간이라고 부르지 않는다. 호스트가 진단 counter를 지원하지 않아도 실행을 실패시키지 않는다.

이 변경은 지연 원인을 구분하기 위한 계측이다. Test 3의 3.2ms 지연 자체를 제거한 수정은 아니다. 따라서 측정 안정성 Major를 해결한 제출본으로 취급하지 않는다. 프로토콜 버전과 helper hash를 바꿔 예전 결과와 섞어 통과 근거로 삼지 못하게 했다.

## 리뷰별 상태

| 요구 | 이번 코드/확인 | 남은 판정 근거 |
|---|---|---|
| 실제 성능과 headroom | shared 경유 제거·두 private buffer·기존 pointer/page 재사용을 구현 | 실제 GPU 이득과 simple-vector 대비 격차 |
| 호스트별 편차·지연 | CPU 진단 추가, 기존 실패 및 보호 기준 유지 | 지연 제거와 후보의 호스트별 일관성 |
| startup/Gen5 불일치 | 현재 PR의 filesystem startup + 양쪽 trusted Gen5/UVM admission 보존 | 플랫폼의 세션 전 호스트 교체 보장은 하지 않음 |
| reward 정보 노출 Minor | 기존 계약 근거 보존, 보상식/목표 변경 없음 | 사람 리뷰의 justification 수용 |
| 제안서 정확성/보호 | 매 호출 초기화·전체 oracle·negative control·UVM·별도 supervisor 유지 | 기존 승인 구조를 완화하지 않음 |

## 현재 경계

성능 후보 패치와 진단 패치를 분리해 준비했다. 둘 다 현재 PR에 적용하지 않았다. 이 결과를 QA 통과 또는 제출 완료라고 보고하지 않는다. 추가 GPU/프로필 전환을 요청하거나 실행하지 않았다. 현재 baseline은 여전히 5/6이며 /review는 등록하지 않았다.

근거와 검증 로그: device-build.json, review-cpu-tests.log, static.json. 원문 출처와 리뷰 요구의 상세 대조는 staged task의 solution/REVIEW_RESPONSE_8817.md에 있다.
