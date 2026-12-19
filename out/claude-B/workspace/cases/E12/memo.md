# 사건 메모 E12

- 시각: 2026-12-16T22:00:00+09:00
- 사안: key:openai-grad
- 판정: hold (cost_rising), 규칙 R10
- 설명: 평소보다 늘었지만 즉시 알림 기준 아래, 아침 요약
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 1시간 비용: 400원
- 오늘 누적 비용: 6,000원

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 1시간 비용: 400원
근거: 오늘 누적 비용: 6,000원
근거: principle: 1시간에 10만 원이 넘을 때만 즉시 깨우고, 그 아래 증가는 아침 요약으로 받는다

## 결과물(drafter)

- 비용 원인 보고(openai-grad) (deliverables/E12_cost_openai-grad.md)

## 다음 행동

## 다음 행동

- 걸리는 원칙: **P-budget**. 1시간 비용 400원은 즉시 알림 기준인 1시간 10만 원보다 훨씬 낮아서 지금 깨우지 않고 아침 요약으로 넘긴다.
- 서연은 아침 요약에서 오늘 누적 6,000원이 평소보다 늘어난 까닭을 확인한다. 지금 키 폐기나 한도 변경은 하지 않는다.
