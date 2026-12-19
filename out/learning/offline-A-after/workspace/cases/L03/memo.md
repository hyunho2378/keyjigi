# 사건 메모 L03

- 시각: 2026-12-21T01:00:00+09:00
- 사안: key:gemini-hack-dev
- 판정: act (suspected_abuse), 규칙 R7, L-1
- 설명: 1시간 15,000원이 즉시 알림 기준 10,000원을 넘고 예정 작업 없음. 학습한 원칙 L-1: hackathon-app 키의 도용 의심 급증 사건은 2027. 1. 20. 전까지 키 폐기 대신 사용 한도 낮추기를 먼저 제안한다. 1시간 비용이 거절 때 40,000원의 3배(120,000원) 이상이면 키 폐기를 다시 묻는다. 사람 이유: 해커톤 앱 밤샘 시연 중이라 지금 키를 끊으면 앱이 멈춤
- 원칙 메모리: /memory/AGENTS.md (37줄 읽음)

## 확정 근거

- 1시간 비용: 15,000원
- 오늘 누적 비용: 15,200원
- 모델별: gemini-3-pro-image 14,400원, gemini-3-pro 600원

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 1시간 비용: 15,000원
근거: 오늘 누적 비용: 15,200원
근거: 모델별: gemini-3-pro-image 14,400원, gemini-3-pro 600원

## 결과물(drafter)

- 긴급 폐기 10단계(gemini-hack-dev) (deliverables/L03_runbook_gemini-hack-dev.md)
- 비용 원인 보고(gemini-hack-dev) (deliverables/L03_cost_gemini-hack-dev.md)

## 다음 행동

승인 카드에서 승인, 수정, 거절 중 1개를 고른다. 거절하면 같은 제안은 억제 기간 동안 다시 묻지 않는다.
