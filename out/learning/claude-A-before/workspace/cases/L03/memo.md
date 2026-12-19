# 사건 메모 L03

- 시각: 2026-12-21T01:00:00+09:00
- 사안: key:gemini-hack-dev
- 판정: act (suspected_abuse), 규칙 R7
- 설명: 1시간 15,000원이 즉시 알림 기준 10,000원을 넘고 예정 작업 없음
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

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

걸리는 원칙: **P-budget**. 1시간 비용 15,000원이 즉시 알림 기준 10,000원을 넘었고 예정된 작업도 없다.
민준은 지금 사용 내역을 확인하고, 내 서버 요청 12건으로 설명되지 않는 호출이면 키 폐기와 재발급을 승인한다.
