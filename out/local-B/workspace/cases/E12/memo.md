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
근거: 이번 달 누적 비용: 27,000원

## 결과물(drafter)

- 비용 원인 보고(openai-grad) (deliverables/E12_cost_openai-grad.md)

## 다음 행동

**다음 행동**  
- **P-budget**  
- 서연은 오늘의 비용이 10만 원 이하이므로, 아침 요약을 통해 비용 변동을 확인하도록 한다.  
- 3시간 이내에 비용 변동이 10만 원을 초과하면 즉시 알림을 받도록 설정한다.
