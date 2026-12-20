# gpt-realtime 종료(2027-01-20)에 맞춰 gpt-realtime-2로 교체

- 공지일: 2026-10-14
- 출처: https://developers.openai.com/api/docs/deprecations
- 저장소: hackathon-app
- 다음 시연: 2027-02-01

## 바꾸는 호출 위치

- src/voice.ts 6번째 줄: `return client.realtime.connect({ model: "gpt-realtime" });`

## 제외한 언급(주석과 문서)

- README.md 3번째 줄 (문서)

## 오류 로그

- 없음

## 시연 전 시험

- [ ] gpt-realtime-2로 바꾼 뒤 주요 기능 1번씩 호출
- [ ] 응답 형식과 길이 비교
- [ ] 단가 차이 확인(연동 시 가격표 기준)

## 변경(diff)

```diff
--- a/src/voice.ts
+++ b/src/voice.ts
@@ -3,5 +3,5 @@
 const client = new OpenAI({ apiKey: process.env.OPENAI_API_KEY });
 
 export function openVoiceSession() {
-  return client.realtime.connect({ model: "gpt-realtime" });
+  return client.realtime.connect({ model: "gpt-realtime-2" });
 }
```
