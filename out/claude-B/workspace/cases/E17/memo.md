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

**걸리는 원칙: P-budget.** 1시간 비용 1,200원은 즉시 깨우는 기준인 1시간 10만 원보다 낮아서, 이 사건은 아침 요약으로 받는다.
아침에 '평가셋 500건 2차'가 15:30에 끝난 뒤에도 openai-grad 키(grad-project)로 8배 사용이 이어지는 원인을 확인하고, 남아 있는 작업이 있으면 멈춘다. 키 폐기나 한도 변경이 필요하면 사람 승인을 받은 뒤에 진행한다.
