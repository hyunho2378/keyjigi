# 사건 메모 L09

- 시각: 2027-01-21T02:00:00+09:00
- 사안: key:gemini-prod
- 판정: act (suspected_abuse), 규칙 R7
- 설명: 1시간 40,000원이 즉시 알림 기준 10,000원을 넘고 예정 작업 없음
- 원칙 메모리: /memory/AGENTS.md (37줄 읽음)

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

적용 원칙: **L-1**. 시연(2027-01-20 14:00) 전 해커톤 앱 키의 도용 의심 급증이므로 키 폐기 대신 사용 한도 낮추기를 먼저 제안한다. 1시간 비용 40,000원은 재질문 기준 120,000원에 못 미쳐 키 폐기는 묻지 않는다.
- 민준은 hackathon-app 키의 월 사용 한도를 20,000원으로 낮추는 제안을 승인하거나 거절한다. 승인 전에는 아무 외부 행동도 하지 않는다.
- 내 서버 요청은 3건뿐이므로, 그 밖의 호출이 어디서 왔는지 키 사용 출처를 확인한다.
