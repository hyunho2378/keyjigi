# 사건 메모 E18

- 시각: 2026-12-17T10:00:00+09:00
- 사안: model:claude-sonnet-4-5:grad-project
- 판정: act (model_retired), 규칙 R11
- 설명: 이미 종료된 모델을 코드가 부르고 있어요.
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 모델: claude-sonnet-4-5
- 종료일: 2026-11-30
- 오류 로그: 2026-12-17T03:12:44+09:00 batch/run_eval.py 404 not_found_error model: claude-sonnet-4-5

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_schedule, find_model_usage, get_profile
근거: 모델: claude-sonnet-4-5
근거: 종료일: 2026-11-30
근거: 오류 로그: 2026-12-17T03:12:44+09:00 batch/run_eval.py 404 not_found_error model: claude-sonnet-4-5

## 결과물(drafter)

- claude-sonnet-4-5 종료(2026-11-30) 뒤 404 오류를 막으려고 claude-sonnet-5-5로 교체 (deliverables/E18_pr_grad-project.md)

## 다음 행동

승인 카드에서 승인, 수정, 거절 중 1개를 고른다. 거절하면 같은 제안은 억제 기간 동안 다시 묻지 않는다.
