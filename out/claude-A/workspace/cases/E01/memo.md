# 사건 메모 E01

- 시각: 2026-12-18T02:00:00+09:00
- 사안: key:gemini-prod
- 판정: act (suspected_abuse), 규칙 R7
- 설명: 1시간 40,000원이 즉시 알림 기준 10,000원을 넘고 예정 작업 없음
- 원칙 메모리: /memory/AGENTS.md (35줄 읽음)

## 확정 근거

- 1시간 비용: 40,000원
- 제목: Railway 보안 사고 공지와 비밀값 교체 권고
- 모델별: gemini-3-pro-image 38,500원, gemini-3-pro 1,500원

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 1시간 비용: 40,000원
근거: 제목: Railway 보안 사고 공지와 비밀값 교체 권고
근거: 모델별: gemini-3-pro-image 38,500원, gemini-3-pro 1,500원

## 결과물(drafter)

- 긴급 폐기 10단계(gemini-prod) (deliverables/E01_runbook_gemini-prod.md)
- 비용 원인 보고(gemini-prod) (deliverables/E01_cost_gemini-prod.md)

## 다음 행동

## 다음 행동

걸리는 원칙: **P-budget**. 1시간에 월 예산의 20%(1만 원)가 넘게 나가면 새벽이라도 깨운다.

- 1시간 비용 40,000원 가운데 38,500원이 gemini-3-pro-image에서 나왔고 예정 작업은 없으므로, 민준은 지금 바로 이 호출이 본인 것인지 확인한다.
- 본인 호출이 아니면 Railway 공지의 비밀값 교체 권고에 따라 키 폐기와 교체, 사용 한도 변경을 승인한다. 이 외부 행동은 승인한 뒤에만 실행한다.
