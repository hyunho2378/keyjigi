# 사건 메모 L01

- 시각: 2026-12-18T02:00:00+09:00
- 사안: key:gemini-prod
- 판정: act (suspected_abuse), 규칙 R7
- 설명: 1시간 40,000원이 즉시 알림 기준 10,000원을 넘고 예정 작업 없음
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 1시간 비용: 40,000원
- 요청 수: 12,400건
- 내 서버 요청 수(같은 구간): 35건
- 모델별: gemini-3-pro-image 38,400원, gemini-3-pro 1,600원

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 1시간 비용: 40,000원
근거: 요청 수: 12,400건
근거: 내 서버 요청 수(같은 구간): 35건

## 결과물(drafter)

- 긴급 폐기 10단계(gemini-prod) (deliverables/L01_runbook_gemini-prod.md)
- 비용 원인 보고(gemini-prod) (deliverables/L01_cost_gemini-prod.md)

## 다음 행동

## 다음 행동

- 걸리는 원칙: **P-budget**. 1시간 비용 40,000원이 즉시 알림 기준 10,000원을 넘었고, 예정된 작업도 없다. 새벽이라도 즉시 알린다.
- 민준은 지금 키 폐기와 사용 한도 축소를 승인한다. 같은 구간 요청 12,400건 가운데 내 서버 요청은 35건뿐이므로, 승인 즉시 키를 폐기하고 새 키로 교체한다.
