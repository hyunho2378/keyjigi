# gpt-image-2 종료(2027-02-10) 대응, gpt-image-2.6-sunburst로 교체

- 공지일: 2026-11-10, 출처 https://developers.openai.com/api/docs/deprecations
- 저장소: grad-project, 다음 시연 2027-02-10
- 에이전트 요약: 오픈AI가 gpt-image-2를 2월 10일에 종료하는데, 그날 0시에 끊기면 졸업작품 최종 제출(2월 10일 18:00)보다 먼저 grad-project의 pipeline/figures.py 22번째 줄 호출이 멈춥니다. 권장 대체인 gpt-image-2.6-sunburst로 바꾸는 PR을 만들어도 될까요? 2월 3일 데모 녹화 전에 병합해 두면 안전합니다.
순서: 1) pipeline/figures.py 22번째 줄의 gpt-image-2를 권장 대체 gpt-image-2.6-sunburst로 바꾸는 PR을 승인한다 2) 로컬 사본을 최신으로 받아 다른 호출 위치가 없는지 확인한다 3) 그림 생성 파이프라인을 한 번 돌려 출력 형식과 비용을 확인한다 4) 2/3 데모 녹화 전에 병합한다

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
