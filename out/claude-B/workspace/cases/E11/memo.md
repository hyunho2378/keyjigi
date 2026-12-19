# 사건 메모 E11

- 시각: 2026-12-18T05:00:00+09:00
- 사안: key:gemini-prod
- 판정: act (suspected_abuse), 규칙 R7
- 설명: 1시간 164,000원이 즉시 알림 기준 100,000원을 넘고 예정 작업 없음
- 원칙 메모리: /memory/AGENTS.md (35줄 읽음)

## 확정 근거

- 1시간 비용: 164,000원
- 제목: Vercel 보안 공지: 환경변수 교체 권고
- 내 서버 요청 수(같은 구간): 8건
- 모델별: gemini-3-pro-image 160,000원, gemini-3-pro 4,000원

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 1시간 비용: 164,000원
근거: 내 서버 요청 수(같은 구간): 8건
근거: 제목: Vercel 보안 공지: 환경변수 교체 권고

## 결과물(drafter)

- 긴급 폐기 10단계(gemini-prod) (deliverables/E11_runbook_gemini-prod.md)
- 비용 원인 보고(gemini-prod) (deliverables/E11_cost_gemini-prod.md)

## 다음 행동

## 다음 행동

걸리는 원칙: **P-budget**. 1시간 비용 164,000원이 즉시 알림 기준 100,000원을 넘었고 예정 작업이 없으므로 아침 요약을 기다리지 않고 바로 알린다.
서연은 키 폐기와 교체를 승인한다. 승인 뒤 Vercel 환경변수의 키 값을 새 키로 바꾸고, 같은 구간 내 서버 요청이 8건뿐인데 비용이 크게 나온 원인이 외부 사용인지 확인한다.
