# 사건 메모 E17

- 시각: 2026-12-17T17:00:00+09:00
- 사안: key:openai-grad
- 판정: act (job_overrun), 규칙 R5, R7
- 설명: '평가셋 500건 2차' 끝(15:30) 뒤에도 8배 유지
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 1시간 비용: 1,200원
- 구간: 2026-12-17 16:00~17:00

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 구간: 2026-12-17 16:00~17:00
근거: 1시간 비용: 1,200원
근거: 작업: 평가셋 500건 2차 2026-12-17 14:00~15:30 (프로젝트 grad-project, 키 openai-grad)

## 결과물(drafter)

- 비용 원인 보고(openai-grad) (deliverables/E17_cost_openai-grad.md)

## 다음 행동

## 다음 행동

걸리는 원칙: **P-schedule**. 캘린더의 '평가셋 500건 2차'는 15:30에 끝났으므로 16:00~17:00 구간의 8배 사용량(1시간 1,200원)은 정상 배치로 볼 수 없다.
민준은 grad-project에서 키 openai-grad로 아직 돌고 있는 평가 작업이나 재시도 루프가 있는지 확인하고, 있으면 중지한다. 원인을 찾지 못하면 키 폐기 여부를 승인해 준다.
