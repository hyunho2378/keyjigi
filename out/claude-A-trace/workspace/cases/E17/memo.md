# 사건 메모 E17

- 시각: 2026-12-17T17:00:00+09:00
- 사안: key:openai-grad
- 판정: act (job_overrun), 규칙 R5, R7, LLM
- 설명: '평가셋 500건 2차' 끝(15:30) 뒤에도 8배 유지
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 작업: 평가셋 500건 2차 2026-12-17 14:00~15:30 (프로젝트 grad-project, 키 openai-grad)
- 구간: 2026-12-17 16:00~17:00
- 이번 달 누적 비용: 33,000원
- 1시간 비용: 1,200원

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 작업: 평가셋 500건 2차 2026-12-17 14:00~15:30 (프로젝트 grad-project, 키 openai-grad)
근거: 구간: 2026-12-17 16:00~17:00
근거: 1시간 비용: 1,200원

## 결과물(drafter)

- 비용 원인 보고(openai-grad) (deliverables/E17_cost_openai-grad.md)

## 다음 행동

## 다음 행동

**걸리는 원칙: P-schedule.** 캘린더에 적힌 '평가셋 500건 2차'가 15:30에 끝났는데도 16:00~17:00에 8배 사용이 이어졌다. 이 구간은 캘린더 배치 예외로 볼 수 없다.

- openai-grad 키로 15:30 이후에도 직접 돌린 작업이 있는지 확인한다. 정상 작업이면 그 배치를 캘린더에 추가한다.
- 본인 작업이 아니면 openai-grad 키 폐기와 교체를 승인한다. 승인 전에는 키에 손대지 않는다.
