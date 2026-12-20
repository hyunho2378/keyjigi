# gemini-2.5-flash-lite 종료(2027-01-19) 대응, gemini-3-flash-lite로 교체

- 공지일: 2026-10-19, 출처 https://ai.google.dev/gemini-api/docs/deprecations
- 저장소: hackathon-app, 다음 시연 2027-01-20
- 에이전트 요약: 구글이 gemini-2.5-flash-lite를 2027년 1월 19일에 종료하는데, 해커톤 앱의 server/gemini.ts 9번째 줄이 이 모델을 직접 부르고 있습니다. 1월 20일 14시 본선 시연보다 하루 이상 먼저 끊기니 오늘 바꿔야 합니다. 권장 대체 모델인 gemini-3-flash-lite로 바꾸는 PR을 만들어도 될지 승인해 주세요.
순서: 1) server/gemini.ts 9번째 줄의 모델 이름을 gemini-3-flash-lite로 바꾸는 PR을 확인한다 2) 로컬에서 해커톤 앱 주요 기능을 새 모델로 시험한다 3) PR을 병합하고 Railway 배포를 확인한다 4) 1월 19일 전에 운영 환경에서 응답이 정상인지 한 번 더 확인한다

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
