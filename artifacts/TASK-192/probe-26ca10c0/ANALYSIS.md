# TASK-192 3차 Probe — HMM 환경 호환성으로 중단

2026-10-28 11:11–11:13 (한국 시간) 실행된 probe 26ca10c0의 실패 원인은
H100 노드의 pageable-memory 접근 기능입니다. 자체 진단은 약 1.65초에 중단됐습니다.
앞선 2차 실행의 12분 제한시간 초과와 다른 원인입니다.

| 관측값 | 1·2차 노드 | 이번 3차 노드 |
|---|---|---|
| GPU | H100 80GB HBM3 | H100 80GB HBM3 |
| NVIDIA driver | 580.159.03 | 595.91.07 |
| pageable_access | 0 | 1 |
| host_page_tables | 0 | 0 |
| mapped_host | 1 | 1 |
| worker UID | 2000 | 2000 |

드라이버 번호만으로 허용 여부를 정한 것은 아닙니다. Worker가 CUDA로 조회한
접근 기능 때문에 다음 검사에서 중단됐습니다.

```text
pageable_access=1 host_page_tables=0 mapped_host=1 uid=2000
ENV: HMM/ATS pageable access is enabled; isolation is not qualified on this node
```

Agent 이미지 준비/healthcheck와 baseline·staged CUDA 컴파일은 성공했습니다.
Worker가 kernel 실행 전에 환경 검사를 거부했으므로 warmup_pairs와 measured_pairs는
모두 빈 배열입니다. 정확성 실패나 성능 저하 결과가 나온 것은 아니며,
큰 입력의 staged 성능은 여전히 측정되지 않았습니다.

이 검사는 proposal 리뷰의 HMM 지적 때문에 존재합니다. HMM에서 kernel이 worker의
pageable host 메모리에 접근할 수 있는 상황을 현재 구현은 지원하지 않습니다.
검사를 지워 실행시키는 것은 해결책이 아닙니다. 이번 결과는 이전에 보류했던
노드 호환성 문제가 실제 운영 환경에서 발생함을 확인해 줍니다.

## 다음 결정

Anthology에 HMM/pageable-memory access가 꺼진 지원 환경을 제공하거나 선택할 수
있는지 확인해야 합니다. 불가능하다면 HMM 환경에서도 worker 제어 상태를 보호하는
실행 경계를 재설계하고 검증해야 합니다. 같은 ZIP을 반복하는 것을 다음 단계로
권하지 않습니다.

새 요구사항의 `environment_unsupported.json`은 사전 환경 불일치의 공식 분류에
활용할 수 있지만, 기능 호환성 자체를 해결하지 않습니다. 이번 Probe는 verifier가
비활성화됐고 해당 marker도 없습니다. 문서의 공식 평가 재시도가 플랫폼 Baseline
probe에도 적용되는지는 확인되지 않았으므로 지원팀에 함께 문의합니다.

지원팀에 보낼 문안은 같은 폴더의 `SUPPORT_REQUEST.md`에 작성했습니다.
메시지는 전송하지 않았고, 새 GPU 실행·Commit·Push도 하지 않았습니다.

증거: `probe-task__XyJtfLp/agent/hicache-timing-probe/timing-report.json`,
`worker-64-1024.log`, `probe-task__XyJtfLp/agent/exit-code.txt`.
