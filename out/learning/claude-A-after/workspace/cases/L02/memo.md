# 사건 메모 L02

- 시각: 2026-12-19T23:00:00+09:00
- 사안: key:gemini-prod
- 판정: act (suspected_abuse), 규칙 R7, L-1
- 설명: 1시간 35,000원이 즉시 알림 기준 10,000원을 넘고 예정 작업 없음. 학습한 원칙 L-1: 해커톤 앱 키의 도용 의심 급증 사건은 2027. 1. 20. 전까지 키 폐기 대신 사용 한도 낮추기를 먼저 제안한다. 1시간 비용이 거절 때의 3배(120,000원) 이상이면 키 폐기를 다시 묻는다
- 원칙 메모리: /memory/AGENTS.md (35줄 읽음)

## 확정 근거

- 1시간 비용: 35,000원
- 내 서버 요청 수(같은 구간): 30건
- 모델별: gemini-3-pro-image 33,600원, gemini-3-pro 1,400원

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 1시간 비용: 35,000원
근거: 내 서버 요청 수(같은 구간): 30건
근거: 모델별: gemini-3-pro-image 33,600원, gemini-3-pro 1,400원

## 결과물(drafter)

- 긴급 폐기 10단계(gemini-prod) (deliverables/L02_runbook_gemini-prod.md)
- 비용 원인 보고(gemini-prod) (deliverables/L02_cost_gemini-prod.md)

## 다음 행동

## 다음 행동

**적용 원칙: L-1(v1)**. 해커톤 앱 키의 도용 의심 급증 사건이고 시연일(2027. 1. 20.) 전이므로 키 폐기 대신 사용 한도 낮추기를 먼저 제안한다. 1시간 비용 35,000원은 재질문 기준 120,000원보다 낮으므로 키 폐기는 묻지 않는다.

- 민준은 해당 키의 사용 한도를 낮출지 승인한다. 내 서버 요청 30건에 비해 비용이 큰 gemini-3-pro-image 호출을 우선 막는 방향이다.
- 한도를 낮춘 뒤에도 1시간 비용이 120,000원 이상으로 오르면 키 폐기 여부를 다시 판단한다.
