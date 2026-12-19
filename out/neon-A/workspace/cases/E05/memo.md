# 사건 메모 E05

- 시각: 2026-12-14T13:00:00+09:00
- 사안: model:gpt-4o:hackathon-app
- 판정: act (model_retiring), 규칙 R11
- 설명: 종료 2027-01-14가 시연 2027-01-20보다 앞
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 모델: gpt-4o
- 종료일: 2027-01-14
- 호출 위치: src/llm.ts 8번째 줄 (코드) model: "gpt-4o",

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_schedule, find_model_usage, get_profile
근거: 모델: gpt-4o
근거: 종료일: 2027-01-14
근거: 호출 위치: src/llm.ts 8번째 줄 (코드) model: "gpt-4o",

## 결과물(drafter)

- gpt-4o 종료(2027-01-14) 대응, gpt-6-luna로 교체 (deliverables/E05_pr_hackathon-app.md)

## 다음 행동

승인 카드에서 승인, 수정, 거절 중 1개를 고른다. 거절하면 같은 제안은 억제 기간 동안 다시 묻지 않는다.
