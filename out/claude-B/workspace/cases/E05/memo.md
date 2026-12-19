# 사건 메모 E05

- 시각: 2026-12-14T13:00:00+09:00
- 사안: model:gpt-4o:hackathon-app
- 판정: act (model_retiring), 규칙 R11
- 설명: 종료 2027-01-14가 시연 2027-02-01보다 앞
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 모델: gpt-4o
- 종료일: 2027-01-14

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_schedule, find_model_usage, get_profile
근거: 종료일: 2027-01-14
근거: 시연: 연구실 성과 발표 시연 2027-02-01 14:00 (프로젝트 hackathon-app)
근거: src/llm.ts 8번째 줄: model: "gpt-4o",

## 결과물(drafter)

- gpt-4o 종료(2027-01-14) 대응, gpt-6-luna로 교체 (deliverables/E05_pr_hackathon-app.md)

## 다음 행동

## 다음 행동

**적용 원칙: P-schedule.** 발표 전에 종료되는 모델은 미리 교체한다. gpt-4o는 2027-01-14에 종료되어 시연(2027-02-01 14:00)보다 먼저 끊긴다.
서연은 src/llm.ts 8번째 줄의 `model: "gpt-4o"`를 후속 모델로 바꾸는 PR을 승인하고, 1월 14일 전에 hackathon-app 시연 흐름을 새 모델로 한 번 돌려 확인한다.
