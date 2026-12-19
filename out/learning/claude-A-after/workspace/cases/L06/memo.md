# 사건 메모 L06

- 시각: 2026-12-22T10:00:00+09:00
- 사안: key:gemini-prod
- 판정: hold (cost_rising), 규칙 R10
- 설명: 평소보다 늘었지만 즉시 알림 기준 아래, 아침 요약
- 원칙 메모리: /memory/AGENTS.md (37줄 읽음)

## 확정 근거

- 1시간 비용: 700원
- 오늘 누적 비용: 2,600원

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 1시간 비용: 700원
근거: 오늘 누적 비용: 2,600원
근거: 내 서버 요청 수(같은 구간): 240건

## 결과물(drafter)

- 비용 원인 보고(gemini-prod) (deliverables/L06_cost_gemini-prod.md)

## 다음 행동

## 다음 행동

이 사건에는 **P-budget**(1시간에 월 예산의 20%인 1만 원을 넘으면 새벽이라도 깨운다) 원칙이 걸린다. 1시간 비용 700원은 이 기준에 크게 못 미치므로 지금 깨우지 않고 아침 요약으로 넘긴다.

- 민준은 아침에 같은 구간 내 서버 요청 240건이 늘어난 비용과 맞는지 확인한다.
- 키 폐기나 한도 변경은 하지 않는다. 다음 1시간 비용이 1만 원을 넘으면 그때 다시 판단한다.
