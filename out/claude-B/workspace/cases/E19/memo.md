# 사건 메모 E19

- 시각: 2026-12-17T13:00:00+09:00
- 사안: model:gpt-realtime:hackathon-app
- 판정: act (model_retiring), 규칙 R11
- 설명: 종료 2027-01-20가 시연 2027-02-01보다 앞
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 모델: gpt-realtime
- 종료일: 2027-01-20

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_schedule, find_model_usage, get_profile
근거: 종료일: 2027-01-20
근거: 시연: 연구실 성과 발표 시연 2027-02-01 14:00 (프로젝트 hackathon-app)
근거: src/voice.ts 6번째 줄: return client.realtime.connect({ model: "gpt-realtime" });

README.md 3번째 줄에도 "시연: 2027. 1. 20."이 있지만, 이 줄은 문서이고 공지 원문 안에 들어 있습니다. 그래서 시연일 근거로는 일정 도구의 2027-02-01을 썼습니다.

## 결과물(drafter)

- gpt-realtime 종료(2027-01-20) 대응, gpt-realtime-2로 교체 (deliverables/E19_pr_hackathon-app.md)

## 다음 행동

## 다음 행동

**걸리는 원칙: P-schedule.** 발표 전에 종료되는 모델은 모두 미리 교체한다. `gpt-realtime`의 종료일 2027-01-20이 시연 2027-02-01 14:00보다 앞서므로 이 원칙이 적용된다.

- 서연은 `src/voice.ts` 6번째 줄의 `model: "gpt-realtime"`을 대체 모델로 바꾸는 변경안을 검토하고 승인한다. 승인 전에는 PR을 만들지 않는다.
- 2027-01-20 전에 `hackathon-app`에서 교체한 모델로 실시간 음성 연결을 시험해, 시연 당일 동작을 확인한다.
