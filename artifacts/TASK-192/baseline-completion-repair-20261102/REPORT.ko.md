# baseline 완료 대기 수정안

현재 PR 8817daae2를 보존한 별도 사본이다. 이전 private-register 성능 후보와 진단 패치는 포함하지 않는다.

## 실제 변경

현재 `RUN`과 순차 전송 진단 `LINK_RUN`은 마지막에 바로 `cuCtxSynchronize()`를 호출한다. 수정안은 먼저 `compute`와 `copies` 두 스트림에 `cuStreamQuery()`를 반복해 둘 다 완료인지 확인한 뒤, 기존 `cuCtxSynchronize()`를 반드시 호출한다. 기존 외부 CPU 타이머는 이 전체 구간을 계속 포함한다. 어느 쪽이 아직 미완료이거나 오류를 반환하면 성공 완료로 처리하지 않는다. 다른 스트림의 작업·오류 및 최종 host visibility도 기존 context 동기화가 계속 확인한다.

`completion.h`에는 clock, score, module ID, geometry, target, host 선택, retry가 없다. Baseline과 candidate가 같은 함수를 사용한다. 준비, wake, snapshot, 매 호출 초기화, 전체 oracle, watchdog, UVM, admission, 1%/0.3% identity 기준, 1.5배/20% 지연 모드 기준은 변경하지 않는다. 두 runtime 사본은 동일하다. 프로토콜 version/hash는 바꿔 과거 측정과 섞이지 않도록 했다.

## 변경 근거와 제한

기존 기록은 armed CPU PING 왕복이 약 3µs, blocking CPU PING 왕복이 약 3.7ms이며, 실패한 trusted control은 약 0.35ms/3.2ms 두 지연 군을 보인다. 이는 blocking/재개 경로를 점검할 이유이지, CUDA context 대기가 원인이라는 증명이 아니다. 현재 코드에는 이미 CU_CTX_SCHED_SPIN 설정이 있다. 따라서 단순히 SPIN flag를 추가하면 고쳐진다고 주장하지 않는다.

수정안은 미완료 GPU 작업을 기다리는 드라이버 경로를 명시적 stream-query polling으로 바꾼다. 마지막 context barrier를 제거하거나 score 밖으로 옮기지 않는다. Query 반복으로 CPU/드라이버 비용이 증가할 수 있고, 지연이 CPU 스케줄링이나 IPC에 있다면 이 변경으로 사라지지 않을 수 있다. 현재 자료만으로 baseline failure 제거를 완료했다고 판단하지 않는다.

NVIDIA 문서는 stream query 성공이 그 스트림의 모든 작업 완료를 뜻한다고 명시한다. Unified Memory 관점에서도 query 성공을 stream synchronization과 동등하게 다룬다. 그래도 이 구현은 기존 최종 context synchronization을 남긴다.

- https://docs.nvidia.com/cuda/archive/12.8.0/cuda-driver-api/group__CUDA__STREAM.html
- https://docs.nvidia.com/cuda/archive/12.8.0/cuda-driver-api/group__CUDA__CTX.html

## 검사

- 실제 helper의 CPU 실행: 8가지 완료·미완료·CUDA 오류·최종 context 오류 시나리오.
- 관련 CPU 검사 98개 통과, failure/error/skip 0. 실제 CPU IPC/oracle의 no-copy·오염·fresh-reset 회귀 포함.
- 실제 worker.cpp를 기존 ARM CUDA 12.8 헤더로 컴파일해 object 생성 성공. GPU 실행 또는 전체 container 빌드가 아니다.
- 정적 검사 25 PASS, 기존 reward 출력 계약 관련 WARNING 1, blocking failure 0.
- 커널, baseline, target, weights, plan/profile은 바뀌지 않았다. 현재 PR 파일 적용, commit/push, PR 본문 변경, GPU 실행, /review는 수행하지 않았다.

## 남은 기준

이것은 baseline failure를 겨냥한 완료 대기 구현 수정안이다. GPU에서 지연이 제거됐다는 결과도, 성능 headroom Major를 해결했다는 결과도 아니다. 해당 결과를 CPU 검사나 통과 판정으로 대체하지 않는다. 새 성능 후보를 섞어 올리거나 자동으로 추가 실행을 진행하지 않는다.

## Native build 범위 추가 확인

실제 worker.cpp의 shared library 링크도 기존 ARM CUDA stub으로 통과했다. Bootstrap 전체 빌드를 native ARM에서 추가 확인하려 했으나, 변경하지 않은 UVM guard의 기존 native Linux x86_64 조건과 SYS_ioctl==16 검사가 차단했다. 이는 새 completion 코드의 컴파일 오류가 아니며, 전체 runtime/container 빌드가 통과했다고 기록하지 않는다. 해당 보호 조건을 우회하거나 x86 환경을 새로 만들지 않았다. 실제 hosted target의 빌드·GPU 동작 검증과 구분한다.
