# 사건 메모 E05

- 시각: 2026-12-14T13:00:00+09:00
- 사안: model:gpt-4o:hackathon-app
- 판정: act (model_retiring), 규칙 R11, LLM
- 설명: 종료 2027-01-14가 시연 2027-01-20보다 앞
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 종료일: 2027-01-14
- src/llm.ts 8번째 줄: model: "gpt-4o",
- 시연: 해커톤 본선 시연 2027-01-20 14:00 (프로젝트 hackathon-app)
- 모델: gpt-4o

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_schedule, find_model_usage, get_profile
근거: 종료일: 2027-01-14
근거: src/llm.ts 8번째 줄: model: "gpt-4o",
근거: 시연: 해커톤 본선 시연 2027-01-20 14:00 (프로젝트 hackathon-app)

## 결과물(drafter)

- gpt-4o 종료(2027-01-14) 대응, gpt-6-luna로 교체 (deliverables/E05_pr_hackathon-app.md)

## 다음 행동

## 다음 행동

- 걸리는 원칙: **P-schedule**. 시연(2027-01-20 14:00) 전에 종료되는 모델은 지금 바꿔야 한다. 이 사건은 종료일(2027-01-14)이 시연보다 6일 앞선다.
- 민준은 src/llm.ts 8번째 줄의 `model: "gpt-4o"`를 후속 모델로 바꾸는 변경(PR)을 승인한다. 그리고 2027-01-14 전에 바꾼 모델로 시연 흐름을 한 번 돌려 확인한다.
