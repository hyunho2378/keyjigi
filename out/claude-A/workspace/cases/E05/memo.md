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

**걸리는 원칙: P-schedule.** `gpt-4o`가 2027-01-14에 종료되어 해커톤 본선 시연(2027-01-20 14:00)보다 앞서므로, 원칙에 따라 지금 모델을 바꾼다.

- 민준은 `src/llm.ts` 8번째 줄의 `model: "gpt-4o"`를 시연일 이후에도 지원되는 모델로 바꾸는 변경을 승인한다.
- 바꾼 모델로 시연 시나리오를 2027-01-14 전에 한 번 돌려 보고 결과를 확인한다.
