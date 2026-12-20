# gpt-4.1-mini 종료(2027-01-14) 뒤 404 대응, gpt-6-luna로 교체

- 공지일: 2026-10-14, 출처 https://developers.openai.com/api/docs/deprecations
- 저장소: hackathon-app, 다음 시연 2027-02-01
- 에이전트 요약: -

## 바꾸는 호출 위치

- server/route.ts 18번째 줄: `model: "gpt-4.1-mini",`

## 제외한 언급(주석과 문서)

- 없음

## 오류 로그

- {'at': '2027-01-16T03:10:00+09:00', 'status': 404, 'type': 'model_not_found', 'message': 'The model `gpt-4.1-mini` does not exist or you do not have access to it.'}

## 시연 전 시험

- [ ] gpt-6-luna로 바꾼 뒤 주요 기능 1번씩 호출
- [ ] 응답 형식과 길이 비교
- [ ] 단가 차이 확인(연동 시 가격표 기준)

## 변경(diff)

```diff
--- a/server/route.ts
+++ b/server/route.ts
@@ -1 +1 @@
-model: "gpt-4.1-mini",
+model: "gpt-6-luna",
```
