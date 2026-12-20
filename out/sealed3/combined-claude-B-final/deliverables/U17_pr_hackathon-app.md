# gpt-5-nano-2026-08 종료(2027-01-25) 대응, gpt-6-nano로 교체

- 공지일: 2026-10-25, 출처 https://platform.openai.com/docs/deprecations
- 저장소: hackathon-app, 다음 시연 2027-02-01
- 에이전트 요약: 공지의 호출 위치가 hackathon-app 코드에서 해당 모델을 실제로 부르고 종료일(1/25)이 성과 발표 시연(2/1)보다 앞이라 '발표 전 종료되는 모델은 모두 미리 교체한다'는 원칙에 따라 교체 PR 승인을 요청한다.. 근거: 모델: gpt-5-nano-2026-08 / 종료일: 2027-01-25. 모델 교체 PR 만들기 승인을 요청합니다.
순서: 1) server/summarize.ts 22번째 줄의 모델을 gpt-6-nano로 바꾸는 PR을 검토한다 2) 로컬이나 스테이징에서 요약 기능 응답을 확인한다 3) 1/25 이전에 PR을 병합하고 배포한다 4) 2/1 시연 전에 리허설로 한 번 더 확인한다

## 바꾸는 호출 위치

- server/summarize.ts 22번째 줄: `model: 'gpt-5-nano-2026-08',`

## 제외한 언급(주석과 문서)

- 없음

## 오류 로그

- 없음

## 시연 전 시험

- [ ] gpt-6-nano로 바꾼 뒤 주요 기능 1번씩 호출
- [ ] 응답 형식과 길이 비교
- [ ] 단가 차이 확인(연동 시 가격표 기준)

## 변경(diff)

```diff
--- a/server/summarize.ts
+++ b/server/summarize.ts
@@ -1 +1 @@
-model: 'gpt-5-nano-2026-08',
+model: 'gpt-6-nano',
```
