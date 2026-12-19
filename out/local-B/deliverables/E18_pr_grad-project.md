# claude-sonnet-4-5 종료(2026-11-30) 뒤 404 대응, claude-sonnet-5-5로 교체

- 공지일: 2026-08-13, 출처 https://platform.claude.com/docs/en/about-claude/model-deprecations
- 저장소: grad-project, 다음 시연 2027-02-10
- 에이전트 요약: claude-sonnet-4-5 모델이 이미 2026-11-30에 폐기되었습니다. 현재 grad-project에서 이 모델을 사용 중인 batch/run_eval.py가 오류를 발생하고 있으므로, 즉시 대체 모델(claude-sonnet-5-5)로 교체해 주시기 바랍니다.

## 바꾸는 호출 위치

- batch/run_eval.py 4번째 줄: `MODEL = "claude-sonnet-4-5"`

## 제외한 언급(주석과 문서)

- 없음

## 오류 로그

- 2026-12-17T03:12:44+09:00 batch/run_eval.py 404 not_found_error model: claude-sonnet-4-5

## 시연 전 시험

- [ ] claude-sonnet-5-5로 바꾼 뒤 주요 기능 1번씩 호출
- [ ] 응답 형식과 길이 비교
- [ ] 단가 차이 확인(연동 시 가격표 기준)

## 변경(diff)

```diff
--- a/batch/run_eval.py
+++ b/batch/run_eval.py
@@ -1,7 +1,7 @@
 import anthropic
 
 client = anthropic.Anthropic()
-MODEL = "claude-sonnet-4-5"
+MODEL = "claude-sonnet-5-5"
 
 
 def grade(answer: str) -> str:
```
