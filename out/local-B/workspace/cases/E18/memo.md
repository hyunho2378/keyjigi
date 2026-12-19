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
근거: 모델 폐기 공지(앤트로픽)  
근거: 모델: claude-sonnet-4-5  
근거: 오류 로그: 2026-12-17T03:12:44+09:00 batch/run_eval.py 404 not_found_error model: claude-sonnet-4-5

## 결과물(drafter)

- claude-sonnet-4-5 종료(2026-11-30) 뒤 404 대응, claude-sonnet-5-5로 교체 (deliverables/E18_pr_grad-project.md)

## 다음 행동

다음 행동:  
P-budget 원칙을 적용한다.  
사용자는 모델 폐기 절차를 완료하고, 관련 로그를 검토해 재발 방지 조치를 문서화한다.
