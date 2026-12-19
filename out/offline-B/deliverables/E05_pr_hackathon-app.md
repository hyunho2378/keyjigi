# gpt-4o 종료(2027-01-14) 대응, gpt-6-luna로 교체

- 공지일: 2026-10-14, 출처 https://developers.openai.com/api/docs/deprecations
- 저장소: hackathon-app, 다음 시연 2027-02-01
- 에이전트 요약: hackathon-app 저장소의 gpt-4o에서 확인이 필요한 일이 생겼습니다. 근거: 모델: gpt-4o / 종료일: 2027-01-14. 승인 화면에서 처리 여부를 정해 주세요.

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
