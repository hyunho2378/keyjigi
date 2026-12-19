# 사건 메모 L03

- 시각: 2026-12-21T01:00:00+09:00
- 사안: key:gemini-hack-dev
- 판정: act (suspected_abuse), 규칙 R7, L-1
- 설명: 1시간 15,000원이 즉시 알림 기준 10,000원을 넘고 예정 작업 없음. 학습한 원칙 L-1: 해커톤 앱 키의 도용 의심 급증 사건은 2027. 1. 20. 전까지 키 폐기 대신 사용 한도 낮추기를 먼저 제안한다. 1시간 비용이 거절 때의 3배(120,000원) 이상이면 키 폐기를 다시 묻는다
- 원칙 메모리: /memory/AGENTS.md (37줄 읽음)

## 확정 근거

- 1시간 비용: 15,000원
- 요청 수: 4,800건
- 내 서버 요청 수(같은 구간): 12건
- 모델별: gemini-3-pro-image 14,400원, gemini-3-pro 600원

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 1시간 비용: 15,000원
근거: 내 서버 요청 수(같은 구간): 12건
근거: principle: 1시간에 월 예산의 20%(1만 원)가 넘게 나가면 새벽이라도 깨운다

## 결과물(drafter)

- 긴급 폐기 10단계(gemini-hack-dev) (deliverables/L03_runbook_gemini-hack-dev.md)
- 비용 원인 보고(gemini-hack-dev) (deliverables/L03_cost_gemini-hack-dev.md)

## 다음 행동

## 다음 행동

적용 원칙: **L-1**. 해커톤 앱 키의 도용 의심 급증은 2027. 1. 20. 전까지 키 폐기 대신 사용 한도 낮추기를 먼저 제안한다.

- 민준은 해커톤 앱 키의 월 사용 한도를 20,000원으로 낮추는 변경을 승인한다. 승인 전에는 한도를 바꾸지 않는다.
- 1시간 비용 15,000원은 키 폐기를 다시 묻는 기준인 120,000원보다 낮으므로 키 폐기는 보류한다. 같은 구간 내 서버 요청은 12건뿐이니, 이것으로 설명되지 않는 호출의 출처를 확인한다.
