# gpt-audio 종료(2027-01-20) 대응, gpt-audio-1.5로 교체

- 공지일: 2026-07-20, 출처 https://developers.openai.com/api/docs/deprecations
- 저장소: hackathon-app, 다음 시연 2027-01-20
- 에이전트 요약: 오픈AI가 gpt-audio 모델을 2027년 1월 20일에 종료한다고 알렸고, hackathon-app의 src/narrate.ts 9번째 줄이 이 모델을 직접 부르고 있습니다. 종료는 내일 0시로 보여 오후 2시 해커톤 본선 시연보다 14시간 먼저 음성 기능이 끊길 수 있습니다. 권장 대체 모델인 gpt-audio-1.5로 바꾸는 PR을 만들어도 될지 승인해 주세요.
순서: 1) src/narrate.ts 9번째 줄의 모델 이름을 gpt-audio-1.5로 바꾸는 PR을 확인한다 2) PR을 승인하고 병합한다 3) 오늘 밤 안에 hackathon-app을 다시 배포한다 4) 음성 내레이션 기능을 한 번 시험해 응답 형식이 같은지 확인한다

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
