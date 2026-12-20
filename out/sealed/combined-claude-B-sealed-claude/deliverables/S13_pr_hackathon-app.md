# gpt-audio 종료(2027-01-20) 대응, gpt-audio-1.5로 교체

- 공지일: 2026-07-20, 출처 https://developers.openai.com/api/docs/deprecations
- 저장소: hackathon-app, 다음 시연 2027-02-01
- 에이전트 요약: 오픈AI가 gpt-audio 모델을 내일(1월 20일) 종료하는데, hackathon-app의 src/narrate.ts 9번째 줄이 아직 이 모델을 부르고 있습니다. 2월 1일 연구실 성과 발표 시연 전에 음성 기능이 멈추지 않도록, 권장 대체인 gpt-audio-1.5로 바꾸는 PR을 만들어도 될까요?
순서: 1) src/narrate.ts 9번째 줄의 AUDIO_MODEL 값을 "gpt-audio"에서 "gpt-audio-1.5"로 바꾸는 PR을 검토한다 2) 로컬에서 내레이션 음성 생성이 정상인지 한 번 돌려 본다 3) PR을 병합하고 배포한다 4) 시연 리허설 때 음성 기능을 다시 확인한다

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
