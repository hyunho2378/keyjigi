# gpt-4o 종료(2027-01-14) 대응, gpt-6-luna로 교체

- 공지일: 2026-10-14, 출처 https://developers.openai.com/api/docs/deprecations
- 저장소: hackathon-app, 다음 시연 2027-01-20
- 에이전트 요약: 오픈AI가 gpt-4o를 2027년 1월 14일에 종료하는데, hackathon-app의 src/llm.ts 8번째·16번째 줄이 아직 gpt-4o를 부르고 있습니다. 종료일이 1월 20일 해커톤 본선 시연보다 6일 앞이라 그대로 두면 시연 때 요약 기능이 멈춥니다. 권장 대체 모델 gpt-6-luna로 바꾸는 PR을 만들어도 될까요?
순서: 1) PR에서 src/llm.ts 8번째·16번째 줄의 gpt-4o 를 gpt-6-luna 로 바꾼 내용을 확인한다 2) 로컬에서 요약 기능을 돌려 응답 속도와 품질을 확인한다 3) README.md 의 모델 설명도 맞게 고친다 4) 문제없으면 PR을 병합하고 배포한다 5) 1월 14일 전에 시연 리허설을 한 번 돌린다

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
