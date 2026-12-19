# 사건 메모 L04

- 시각: 2026-12-21T03:00:00+09:00
- 사안: key:gemini-grad
- 판정: act (suspected_abuse), 규칙 R7
- 설명: 1시간 30,000원이 즉시 알림 기준 10,000원을 넘고 예정 작업 없음
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 1시간 비용: 30,000원
- 내 서버 요청 수(같은 구간): 0건
- 오늘 누적 비용: 30,400원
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

해당 원칙은 **P-budget**(1시간에 월 예산의 20%인 1만 원이 넘게 나가면 새벽이라도 깨운다)이다. 1시간 비용이 30,000원이고 같은 구간에 내 서버 요청이 0건이라 외부 사용으로 보인다. 지금 사용자를 깨워 알린다.

- 민준이 키 폐기와 재발급을 승인한다. 승인 전에는 키를 폐기하지 않는다.
- 새 키로 앱을 다시 배포한 뒤 사용량 한도를 낮추는 변경도 승인한다.
