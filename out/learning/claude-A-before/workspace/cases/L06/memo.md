# 사건 메모 L06

- 시각: 2026-12-22T10:00:00+09:00
- 사안: key:gemini-prod
- 판정: hold (cost_rising), 규칙 R10
- 설명: 평소보다 늘었지만 즉시 알림 기준 아래, 아침 요약
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 1시간 비용: 700원
- 오늘 누적 비용: 2,600원

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 1시간 비용: 700원
근거: 내 서버 요청 수(같은 구간): 240건
근거: 이번 달 누적 비용: 281,000원

## 결과물(drafter)

- 비용 원인 보고(gemini-prod) (deliverables/L06_cost_gemini-prod.md)

## 다음 행동

## 다음 행동

**걸리는 원칙: P-budget** (1시간에 1만 원을 넘으면 새벽이라도 깨운다). 이번 1시간 비용 700원은 기준 1만 원보다 낮아서 판정은 hold이고, 아침 요약으로 넘긴다.

- 아침 요약에서 늘어난 호출 240건이 내 서버 요청과 맞는지 확인한다.
- 이번 달 누적 281,000원이 월 예산 5만 원을 넘었으므로 한도 조정 여부를 직접 정한다. 승인 전에는 아무것도 바꾸지 않는다.
