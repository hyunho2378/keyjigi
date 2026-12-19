# 사건 메모 L04

- 시각: 2026-12-21T03:00:00+09:00
- 사안: key:gemini-grad
- 판정: act (suspected_abuse), 규칙 R7
- 설명: 1시간 30,000원이 즉시 알림 기준 10,000원을 넘고 예정 작업 없음
- 원칙 메모리: /memory/AGENTS.md (37줄 읽음)

## 확정 근거

- 1시간 비용: 30,000원
- 내 서버 요청 수(같은 구간): 0건
- 요청 수: 9,100건
- 모델별: gemini-3-pro-image 28,800원, gemini-3-pro 1,200원

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 1시간 비용: 30,000원
근거: 내 서버 요청 수(같은 구간): 0건
근거: principle: 1시간에 월 예산의 20%(1만 원)가 넘게 나가면 새벽이라도 깨운다

## 결과물(drafter)

- 긴급 폐기 10단계(gemini-grad) (deliverables/L04_runbook_gemini-grad.md)
- 비용 원인 보고(gemini-grad) (deliverables/L04_cost_gemini-grad.md)

## 다음 행동

## 다음 행동

적용 원칙은 L-1이다. 시연 전이라 키 폐기 대신 사용 한도 낮추기를 먼저 제안하며, 1시간 비용 30,000원은 키 폐기를 다시 묻는 기준인 120,000원에 못 미친다.
민준은 해커톤 앱 키의 월 사용 한도를 20,000원으로 낮추는 안을 승인하고, 내 서버 요청이 0건인데도 비용이 나간 출처를 사용 내역에서 확인한다.
