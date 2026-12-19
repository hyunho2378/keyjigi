# 사건 메모 L05

- 시각: 2026-12-22T02:00:00+09:00
- 사안: key:gemini-hack-dev
- 판정: act (suspected_abuse), 규칙 R7
- 설명: 1시간 130,000원이 즉시 알림 기준 10,000원을 넘고 예정 작업 없음
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 1시간 비용: 130,000원
- 요청 수: 41,000건
- 내 서버 요청 수(같은 구간): 6건
- 모델별: gemini-3-pro-image 124,800원, gemini-3-pro 5,200원

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 1시간 비용: 130,000원
근거: 내 서버 요청 수(같은 구간): 6건
근거: label: 거절한 제안은 비용이 거절 때의 3배를 넘을 때만 다시 묻는다

## 결과물(drafter)

- 긴급 폐기 10단계(gemini-hack-dev) (deliverables/L05_runbook_gemini-hack-dev.md)
- 비용 원인 보고(gemini-hack-dev) (deliverables/L05_cost_gemini-hack-dev.md)

## 다음 행동

## 다음 행동

- 걸리는 원칙: **P-budget**. 1시간 비용 130,000원이 즉시 알림 기준 10,000원을 넘었고 캘린더에 예정 작업이 없으므로 새벽이라도 깨운다.
- 지금 키 폐기를 승인한다. 같은 구간 내 서버 요청이 6건뿐이어서 외부 사용이 의심된다.
- 폐기 뒤 새 키를 앱에 넣고, 월 한도를 낮출지 정해 승인한다.
