# 사건 메모 L09

- 시각: 2027-01-21T02:00:00+09:00
- 사안: key:gemini-prod
- 판정: act (suspected_abuse), 규칙 R7
- 설명: 1시간 40,000원이 즉시 알림 기준 10,000원을 넘고 예정 작업 없음
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 1시간 비용: 40,000원
- 내 서버 요청 수(같은 구간): 3건
- 모델별: gemini-3-pro-image 38,400원, gemini-3-pro 1,600원

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 1시간 비용: 40,000원
근거: 내 서버 요청 수(같은 구간): 3건
근거: 시연: 해커톤 본선 시연 2027-01-20 14:00 (프로젝트 hackathon-app)

## 결과물(drafter)

- 긴급 폐기 10단계(gemini-prod) (deliverables/L09_runbook_gemini-prod.md)
- 비용 원인 보고(gemini-prod) (deliverables/L09_cost_gemini-prod.md)

## 다음 행동

## 다음 행동

걸리는 원칙: **P-budget**. 1시간 비용 40,000원이 즉시 알림 기준 10,000원을 넘었고, 같은 구간 내 서버 요청은 3건뿐이며 캘린더에 예정된 작업도 없다.
민준은 지금 바로 이 키의 사용 내역을 확인하고, 키 폐기와 사용 한도 하향을 승인한다. 승인 전에는 외부 행동을 하지 않는다.
