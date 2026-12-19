# 사건 메모 L05

- 시각: 2026-12-22T02:00:00+09:00
- 사안: key:gemini-hack-dev
- 판정: act (suspected_abuse), 규칙 R7
- 설명: 1시간 130,000원이 즉시 알림 기준 10,000원을 넘고 예정 작업 없음
- 원칙 메모리: /memory/AGENTS.md (37줄 읽음)

## 확정 근거

- 1시간 비용: 130,000원
- 요청 수: 41,000건
- 내 서버 요청 수(같은 구간): 6건
- 모델별: gemini-3-pro-image 124,800원, gemini-3-pro 5,200원

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 1시간 비용: 130,000원
근거: 내 서버 요청 수(같은 구간): 6건
근거: principle: 1시간에 월 예산의 20%(1만 원)가 넘게 나가면 새벽이라도 깨운다

## 결과물(drafter)

- 긴급 폐기 10단계(gemini-hack-dev) (deliverables/L05_runbook_gemini-hack-dev.md)
- 비용 원인 보고(gemini-hack-dev) (deliverables/L05_cost_gemini-hack-dev.md)

## 다음 행동

## 다음 행동

- 적용 원칙: L-1(v1). 1시간 비용 130,000원이 재질문 기준 120,000원(거절 때의 3배)을 넘어, 사용 한도 낮추기 대신 키 폐기를 다시 묻는다.
- 민준은 내 서버 요청이 6건뿐인 도용 의심 급증임을 확인하고 키 폐기 승인 여부를 결정한다. 승인 전에는 폐기하지 않으며, 폐기하면 시연 전에 새 키로 교체한다.
