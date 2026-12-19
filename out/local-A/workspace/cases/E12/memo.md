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
근거: 1시간 비용: 400원 (구간: 2026-12-16 21:00~22:00)

## 결과물(drafter)

- 비용 원인 보고(openai-grad) (deliverables/E12_cost_openai-grad.md)

## 다음 행동

다음 행동  
P-budget  

민준은 오늘 1시간 사용 비용이 400원으로 월 예산의 20%(1만 원) 이하이므로 추가 알림은 필요 없다.  
다만, 12시간 이내에 경보가 미조치되면 키 폐기를 요청하도록 한다.
