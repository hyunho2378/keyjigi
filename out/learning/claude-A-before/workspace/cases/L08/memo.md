# 사건 메모 L08

- 시각: 2026-12-24T01:00:00+09:00
- 사안: key:gemini-prod
- 판정: act (suspected_abuse), 규칙 R7
- 설명: 1시간 45,000원이 즉시 알림 기준 10,000원을 넘고 예정 작업 없음
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 1시간 비용: 45,000원
- 요청 수: 13,900건
- 내 서버 요청 수(같은 구간): 28건
- 모델별: gemini-3-pro-image 43,200원, gemini-3-pro 1,800원

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 1시간 비용: 45,000원
근거: 내 서버 요청 수(같은 구간): 28건
근거: principle: 1시간에 월 예산의 20%(1만 원)가 넘게 나가면 새벽이라도 깨운다

## 결과물(drafter)

- 긴급 폐기 10단계(gemini-prod) (deliverables/L08_runbook_gemini-prod.md)
- 비용 원인 보고(gemini-prod) (deliverables/L08_cost_gemini-prod.md)

## 다음 행동

## 다음 행동

- 걸리는 원칙: **P-budget** (1시간에 월 예산의 20%(1만 원)가 넘게 나가면 새벽이라도 깨운다)
- 1시간에 45,000원이 나갔지만 내 서버 요청은 28건뿐이다. 키가 외부에서 쓰이고 있을 수 있으므로 지금 바로 키 폐기와 사용 한도 축소를 승인한다.
- 승인 뒤 새 키를 발급해 앱에 반영하고, 대시보드에서 45,000원이 청구된 구간의 호출 출처를 확인한다.
