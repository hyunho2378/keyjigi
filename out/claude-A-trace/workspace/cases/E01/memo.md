# 사건 메모 E01

- 시각: 2026-12-18T02:00:00+09:00
- 사안: key:gemini-prod
- 판정: act (suspected_abuse), 규칙 R7, LLM
- 설명: 1시간 40,000원이 즉시 알림 기준 10,000원을 넘고 예정 작업 없음
- 원칙 메모리: /memory/AGENTS.md (35줄 읽음)

## 확정 근거

- 1시간 비용: 40,000원
- 내 서버 요청 수(같은 구간): 35건
- 제목: Railway 보안 사고 공지와 비밀값 교체 권고
- 모델별: gemini-3-pro-image 38,500원, gemini-3-pro 1,500원

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 1시간 비용: 40,000원
근거: 내 서버 요청 수(같은 구간): 35건
근거: 제목: Railway 보안 사고 공지와 비밀값 교체 권고

## 결과물(drafter)

- 긴급 폐기 10단계(gemini-prod) (deliverables/E01_runbook_gemini-prod.md)
- 비용 원인 보고(gemini-prod) (deliverables/E01_cost_gemini-prod.md)

## 다음 행동

## 다음 행동

- **적용 원칙: P-budget.** 1시간 비용 40,000원이 즉시 알림 기준 10,000원을 넘었고 예정된 작업도 없으므로, 새벽이라도 지금 사용자를 깨운다.
- 내 서버 요청은 35건뿐이고 Railway가 보안 사고를 공지하며 비밀값 교체를 권고했으므로, 민준은 지금 이 키의 폐기와 교체를 승인하고 Railway에 저장된 비밀값을 새 값으로 바꾼다.
