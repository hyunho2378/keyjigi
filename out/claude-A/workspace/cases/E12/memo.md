# 사건 메모 E12

- 시각: 2026-12-16T22:00:00+09:00
- 사안: key:openai-grad
- 판정: hold (cost_rising), 규칙 R10
- 설명: 평소보다 늘었지만 즉시 알림 기준 아래, 아침 요약
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 1시간 비용: 400원
- 오늘 누적 비용: 6,000원

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 1시간 비용: 400원
근거: 오늘 누적 비용: 6,000원
근거: 키 openai-grad: 오픈AI, 프로젝트 grad-project, 상태 사용 중, 끝 4자리 k_YQ, 평소 1시간 150원, 평소 하루 2,000원

## 결과물(drafter)

- 비용 원인 보고(openai-grad) (deliverables/E12_cost_openai-grad.md)

## 다음 행동

## 다음 행동

- 적용 원칙: **P-budget**. 1시간 비용 400원은 즉시 알림 기준인 1시간 1만 원보다 낮다. 그래서 새벽에 깨우지 않고 아침 요약으로 전한다(판정 hold 유지).
- 사용자가 할 일:
  1. 아침에 openai-grad(끝 4자리 k_YQ)의 오늘 호출을 확인한다. 평소(1시간 150원, 하루 2,000원)보다 늘어난 부분이 본인 작업인지 본다.
  2. 본인 작업이 아니면 키 폐기를 승인한다. 본인 작업이면 따로 조치하지 않는다.
