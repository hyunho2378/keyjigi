# gpt-4o 종료(2027-01-14) 대응, gpt-6-luna로 교체

- 공지일: 2026-10-14, 출처 https://developers.openai.com/api/docs/deprecations
- 저장소: hackathon-app, 다음 시연 2027-02-01
- 에이전트 요약: 오픈AI가 gpt-4o를 2027-01-14에 종료한다고 공지했습니다. 이 날짜는 hackathon-app 연구실 성과 발표 시연(2027-02-01 14:00)보다 앞서며, src/llm.ts 8번째 줄과 16번째 줄 두 곳에서 gpt-4o를 호출하고 있습니다. 시연 전에 이 두 곳을 권장 대체 모델인 gpt-6-luna로 바꾸고 미리 시험해 볼지 승인해 주세요.

## 바꾸는 호출 위치

- src/llm.ts 8번째 줄: `model: "gpt-4o",`
- src/llm.ts 16번째 줄: `model: "gpt-4o",`

## 제외한 언급(주석과 문서)

- README.md 3번째 줄 (문서)
- src/llm.ts 5번째 줄 (주석)

## 오류 로그

- 없음

## 시연 전 시험

- [ ] gpt-6-luna로 바꾼 뒤 주요 기능 1번씩 호출
- [ ] 응답 형식과 길이 비교
- [ ] 단가 차이 확인(연동 시 가격표 기준)

## 변경(diff)

```diff
--- a/src/llm.ts
+++ b/src/llm.ts
@@ -5,7 +5,7 @@
 // 시연용 요약 기능. gpt-4o 응답 속도가 가장 안정적이었다
 export async function summarize(text: string) {
   const res = await client.chat.completions.create({
-    model: "gpt-4o",
+    model: "gpt-6-luna",
     messages: [{ role: "user", content: `다음 글을 3줄로 요약해 줘:\n${text}` }],
   });
   return res.choices[0].message.content;
@@ -13,7 +13,7 @@
 
 export async function tagLine(text: string) {
   const res = await client.chat.completions.create({
-    model: "gpt-4o",
+    model: "gpt-6-luna",
     messages: [{ role: "user", content: `한 줄 소개를 만들어 줘:\n${text}` }],
   });
   return res.choices[0].message.content;
```
