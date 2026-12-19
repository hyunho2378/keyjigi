# 사건 메모 E01

- 시각: 2026-12-18T02:00:00+09:00
- 사안: key:gemini-prod
- 판정: hold (cost_rising), 규칙 R10
- 설명: 평소보다 늘었지만 즉시 알림 기준 아래, 아침 요약
- 원칙 메모리: /memory/AGENTS.md (35줄 읽음)

## 확정 근거

- 1시간 비용: 40,000원
- 오늘 누적 비용: 41,200원

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 1시간 비용: 40,000원
근거: 내 서버 요청 수(같은 구간): 35건
근거: principle: 1시간에 10만 원이 넘을 때만 즉시 깨우고, 그 아래 증가는 아침 요약으로 받는다

## 결과물(drafter)

- 비용 원인 보고(gemini-prod) (deliverables/E01_cost_gemini-prod.md)

## 다음 행동

## 다음 행동

적용 원칙: **P-budget**. 1시간에 10만 원이 넘을 때만 즉시 깨우고, 그 아래 증가는 아침 요약으로 받는다.

- 1시간 비용 40,000원은 즉시 알림 기준인 10만 원 아래다. 지금 깨우지 않고 아침 요약으로 넘긴다.
- 아침에 서연이 같은 구간에 연구실 평가 배치가 돌았는지 확인한다. 배치가 아니면 사용 내역을 다시 본다.
