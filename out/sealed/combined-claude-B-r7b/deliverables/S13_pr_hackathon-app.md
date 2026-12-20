# gpt-audio 종료(2027-01-20) 대응, gpt-audio-1.5로 교체

- 공지일: 2026-07-20, 출처 https://developers.openai.com/api/docs/deprecations
- 저장소: hackathon-app, 다음 시연 2027-02-01
- 에이전트 요약: 오픈AI가 gpt-audio를 2027-01-20에 종료해서 오늘 밤 0시부터 hackathon-app의 src/narrate.ts 9번째 줄 호출이 끊길 수 있어요. 2월 1일 시연 전에 바꿔야 하니, 권장 대체 모델 gpt-audio-1.5로 바꾸는 PR을 만들어도 될지 승인해 주세요.
순서: 1) src/narrate.ts 9번째 줄의 gpt-audio를 gpt-audio-1.5로 바꾸는 PR을 검토한다 2) 로컬에서 내레이션 기능을 한 번 실행해 음성 출력을 확인한다 3) PR을 병합하고 오늘 밤 안에 배포한다

## 바꾸는 호출 위치

- src/narrate.ts 9번째 줄: `const AUDIO_MODEL = "gpt-audio";`

## 제외한 언급(주석과 문서)

- 없음

## 오류 로그

- 없음

## 시연 전 시험

- [ ] gpt-audio-1.5로 바꾼 뒤 주요 기능 1번씩 호출
- [ ] 응답 형식과 길이 비교
- [ ] 단가 차이 확인(연동 시 가격표 기준)

## 변경(diff)

```diff
--- a/src/narrate.ts
+++ b/src/narrate.ts
@@ -1 +1 @@
-const AUDIO_MODEL = "gpt-audio";
+const AUDIO_MODEL = "gpt-audio-1.5";
```
