# 사건 메모 E19

- 시각: 2026-12-17T13:00:00+09:00
- 사안: model:gpt-realtime:hackathon-app
- 판정: hold (retire_on_demo_day), 규칙 R11
- 설명: 종료일과 시연일이 같은 2027-01-20, 시각 확인 필요
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 모델: gpt-realtime
- 종료일: 2027-01-20

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_schedule, find_model_usage, get_profile
근거: 종료일: 2027-01-20
근거: 시연: 해커톤 본선 시연 2027-01-20 14:00 (프로젝트 hackathon-app)
근거: src/voice.ts 6번째 줄: return client.realtime.connect({ model: "gpt-realtime" });

## 결과물(drafter)

결과물 없음

## 다음 행동

## 다음 행동

- 적용 원칙: **P-schedule**. 시연 전에 종료되는 모델은 지금 바꿔야 한다.
- 민준은 공급사 공지에서 gpt-realtime 종료 시각을 시간대까지 확인한다. 종료가 2027-01-20 14:00(시연) 이전이면 src/voice.ts 6번째 줄의 모델을 시연 전에 교체한다.
- 종료 시각을 확인하기 전까지 판정은 hold로 둔다. 코드 교체 PR은 민준이 승인한 뒤에만 올린다.
