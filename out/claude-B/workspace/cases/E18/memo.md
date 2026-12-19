# 사건 메모 E18

- 시각: 2026-12-17T10:00:00+09:00
- 사안: model:claude-sonnet-4-5:grad-project
- 판정: act (model_retired), 규칙 R11
- 설명: 이미 종료된 모델을 코드가 호출
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 모델: claude-sonnet-4-5
- 종료일: 2026-11-30
- 오류 로그: 2026-12-17T03:12:44+09:00 batch/run_eval.py 404 not_found_error model: claude-sonnet-4-5

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_schedule, find_model_usage, get_profile
근거: 종료일: 2026-11-30
근거: 호출 위치: batch/run_eval.py 4번째 줄 (코드) MODEL = "claude-sonnet-4-5"
근거: 오류 로그: 2026-12-17T03:12:44+09:00 batch/run_eval.py 404 not_found_error model: claude-sonnet-4-5

## 결과물(drafter)

- claude-sonnet-4-5 종료(2026-11-30) 뒤 404 대응, claude-sonnet-5-5로 교체 (deliverables/E18_pr_grad-project.md)

## 다음 행동

## 다음 행동

이 사건에는 **P-schedule** 원칙이 걸린다. 발표 시연(2027. 2. 1. 14:00) 전에 종료되는 모델은 모두 미리 교체한다는 원칙인데, `claude-sonnet-4-5`는 이미 2026-11-30에 종료되었다.

- 서연은 `batch/run_eval.py` 4번째 줄의 `MODEL` 값을 현행 모델로 바꾸는 수정안을 검토하고 승인한다. PR은 승인 뒤에만 연다.
- 평가 배치를 한 번 다시 돌려 404 `not_found_error`가 사라졌는지 확인하고, 발표 시연 전에 같은 모델을 부르는 다른 코드가 없는지 점검한다.
