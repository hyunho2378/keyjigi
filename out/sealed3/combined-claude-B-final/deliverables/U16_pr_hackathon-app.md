# gemini-2.5-flash-lite 종료(2027-01-19) 대응, gemini-3-flash-lite로 교체

- 공지일: 2026-10-19, 출처 https://ai.google.dev/gemini-api/docs/deprecations
- 저장소: hackathon-app, 다음 시연 2027-02-01
- 에이전트 요약: 구글이 gemini-2.5-flash-lite를 2027년 1월 19일에 종료한다고 공지했고, hackathon-app의 server/gemini.ts 9번째 줄이 이 모델을 직접 부르고 있습니다. 종료가 2월 1일 성과 발표 시연(일정상 1월 20일 해커톤 본선)보다 앞이라 그대로 두면 시연 때 호출이 끊깁니다. 권장 대체 모델 gemini-3-flash-lite로 바꾸는 PR을 만들어도 될지 승인해 주세요.
순서: 1) server/gemini.ts 9번째 줄의 모델을 gemini-3-flash-lite로 바꾸는 PR을 승인한다 2) 로컬에서 hackathon-app 주요 호출 흐름을 테스트한다 3) 1월 19일 전에 병합하고 배포한다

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
