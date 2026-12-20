# gpt-image-2 종료(2027-02-10) 대응, gpt-image-2.6-sunburst로 교체

- 공지일: 2026-11-10, 출처 https://developers.openai.com/api/docs/deprecations
- 저장소: grad-project, 다음 시연 2027-02-10
- 에이전트 요약: 오픈AI가 gpt-image-2를 2027년 2월 10일에 종료한다고 공지했고, grad-project의 pipeline/figures.py 22번째 줄 코드가 이 모델을 부르고 있습니다. 종료는 그날 0시라서 같은 날 18시 과제 결과 보고 마감보다 먼저 그림 생성이 끊깁니다. 권장 대체 모델인 gpt-image-2.6-sunburst로 바꾸는 PR을 만들어도 될지 승인해 주세요.

## 바꾸는 호출 위치

- pipeline/figures.py 22번째 줄: `model="gpt-image-2",`

## 제외한 언급(주석과 문서)

- 없음

## 오류 로그

- 없음

## 시연 전 시험

- [ ] gpt-image-2.6-sunburst로 바꾼 뒤 주요 기능 1번씩 호출
- [ ] 응답 형식과 길이 비교
- [ ] 단가 차이 확인(연동 시 가격표 기준)

## 변경(diff)

```diff
--- a/pipeline/figures.py
+++ b/pipeline/figures.py
@@ -1 +1 @@
-model="gpt-image-2",
+model="gpt-image-2.6-sunburst",
```
