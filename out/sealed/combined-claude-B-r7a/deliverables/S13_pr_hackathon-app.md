# gpt-audio 종료(2027-01-20) 대응, gpt-audio-1.5로 교체

- 공지일: 2026-07-20, 출처 https://developers.openai.com/api/docs/deprecations
- 저장소: hackathon-app, 다음 시연 2027-02-01
- 에이전트 요약: 오픈AI가 gpt-audio를 오늘 밤 0시(1/20)에 종료하고 hackathon-app 코드가 이를 부르는 것으로 보이며, 사용자 원칙이 발표 전 종료 모델은 모두 미리 교체하라고 하므로 교체 PR 승인을 요청한다.. 근거: 모델: gpt-audio / 종료일: 2027-01-20. 모델 교체 PR 만들기 승인을 요청합니다.
순서: 1) src/narrate.ts 9번째 줄의 AUDIO_MODEL이 실제로 쓰이는지 확인한다 2) 모델 이름을 gpt-audio에서 gpt-audio-1.5로 바꾸는 PR을 승인한다 3) 음성 생성 경로를 한 번 돌려 출력 형식이 같은지 확인한다 4) 시연 리허설 전에 배포에 반영한다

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
