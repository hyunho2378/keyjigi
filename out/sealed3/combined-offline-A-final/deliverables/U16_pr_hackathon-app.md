# gemini-2.5-flash-lite 종료(2027-01-19) 대응, gemini-3-flash-lite로 교체

- 공지일: 2026-10-19, 출처 https://ai.google.dev/gemini-api/docs/deprecations
- 저장소: hackathon-app, 다음 시연 2027-01-20
- 에이전트 요약: 종료 2027-01-19가 시연 2027-01-20보다 앞. 근거: 모델: gemini-2.5-flash-lite / 종료일: 2027-01-19. 모델 교체 PR 만들기 승인을 요청합니다.

## 바꾸는 호출 위치

- server/gemini.ts 9번째 줄: `const MODEL = 'gemini-2.5-flash-lite';`

## 제외한 언급(주석과 문서)

- 없음

## 오류 로그

- 없음

## 시연 전 시험

- [ ] gemini-3-flash-lite로 바꾼 뒤 주요 기능 1번씩 호출
- [ ] 응답 형식과 길이 비교
- [ ] 단가 차이 확인(연동 시 가격표 기준)

## 변경(diff)

```diff
--- a/server/gemini.ts
+++ b/server/gemini.ts
@@ -1 +1 @@
-const MODEL = 'gemini-2.5-flash-lite';
+const MODEL = 'gemini-3-flash-lite';
```
