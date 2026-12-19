# 사건 메모 E05

- 시각: 2026-12-14T13:00:00+09:00
- 사안: model:gpt-4o:hackathon-app
- 판정: act (model_retiring), 규칙 R11
- 설명: 종료 2027-01-14가 시연 2027-01-20보다 앞
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 모델: gpt-4o
- 종료일: 2027-01-14

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_schedule, find_model_usage, get_profile
근거: 종료일: 2027-01-14
근거: 시연: 해커톤 본선 시연 2027-01-20 14:00 (프로젝트 hackathon-app)
근거: src/llm.ts 8번째 줄: model: "gpt-4o",

## 결과물(drafter)

- gpt-4o 종료(2027-01-14) 대응, gpt-6-luna로 교체 (deliverables/E05_pr_hackathon-app.md)

## 다음 행동

## 다음 행동

**걸리는 원칙: P-schedule.** 시연 전에 종료되는 모델은 지금 바꾼다.

- `src/llm.ts` 8번째 줄의 `gpt-4o`를 종료일 2027-01-14 전에 후속 모델로 바꾸는 변경을 승인한다. PR은 승인 뒤에만 연다.
- 바꾼 모델로 hackathon-app의 시연 흐름을 2027-01-14 전에 한 번 돌려 보고, 2027-01-20 14:00 본선 시연에 대비한다.
