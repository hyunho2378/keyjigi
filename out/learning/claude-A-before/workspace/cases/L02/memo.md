# 사건 메모 L02

- 시각: 2026-12-19T23:00:00+09:00
- 사안: key:gemini-prod
- 판정: act (suspected_abuse), 규칙 R7
- 설명: 1시간 35,000원이 즉시 알림 기준 10,000원을 넘고 예정 작업 없음
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 1시간 비용: 35,000원
- 요청 수: 11,000건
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

걸리는 원칙: **P-budget**. 1시간 비용 35,000원이 기준 10,000원을 넘었고 캘린더에 잡힌 작업도 없어서 새벽이라도 깨우는 사건이다.
민준이 할 일: 비용 대부분(33,600원)이 gemini-3-pro-image에서 나왔으니 내 서버 요청 30건과 실제 호출량이 맞는지 콘솔에서 바로 확인한다. 내 호출이 아니면 키 폐기나 한도 하향을 승인한다.
