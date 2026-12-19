# 실시간 감시 실제 실행 기록

2026-12-19 16:27부터 16:31까지(KST) 이 맥에서 `agent-core watch --once`를 실제 원천에 대고 1번 돌린 결과다. 모델은 Ollama gpt-oss:20b, 프로필은 A, 상태 폴더는 `var/live`다. 전체 소요 시간은 3분 29초다.

## 커넥터별 폴링 결과

| 커넥터 | 상태 | HTTP 코드 | 결과 |
|---|---|---|---|
| github_secret_scanning | ok | 200 | hyunho2378/ai-usage-island 열린 경보 0건 |
| git_commits | ok | 없음(로컬) | agent-core 커밋 17개 검사, 비밀값 후보 3건 |
| openai_usage | disabled | 없음 | 관리자 키 환경변수(OPENAI_ADMIN_KEY) 없음 |
| anthropic_usage | disabled | 없음 | 관리자 키 환경변수(ANTHROPIC_ADMIN_KEY) 없음 |
| deprecations | ok | 200, 200 | OpenAI 공지 표 165행(감시 저장소 일치 6건), Anthropic 공지 표 21행(일치 3건) |
| calendar_ics | ok | 없음(파일) | 예정 작업 2건 |

GitHub 호출은 gh 로그인 토큰(hyunho2378)을 그대로 썼다. 토큰 범위는 `gist`와 `read:org`, `repo`, `workflow`다.

## 파이프라인 통과 결과

대기열에 들어간 이벤트 14건(재고 맥락 1건 포함)이 모두 `done`으로 끝났다.

| 이벤트 | 원천 | 단계 | 판정 | 이유 |
|---|---|---|---|---|
| L-git_comm-0f964105e5 | gitleaks.toml 규칙 예시 문자열 | 사전 차단 | silent | test_key(R3) |
| L-git_comm-7aec459cc6 | 사건 E16 예제 데이터의 가짜 키 | 사전 차단 | silent | test_key(R3) |
| L-git_comm-7a33efa3ee | 같은 가짜 키(make_events.py) | 사전 차단 | silent | duplicate_secret(R6) |
| L-deprecat-eda61173c3 | gpt-4o 종료 2027-01-14, hackathon-app 코드 사용 | judge | act | model_retiring(R11), 승인 대기 |
| L-deprecat-245b88a666 | gpt-realtime 종료 2027-01-20, hackathon-app | judge | hold | retire_on_demo_day(R11) |
| L-deprecat-e663b3f295 | claude-sonnet-4-5-20250929 종료 2026-11-30, grad-project | judge | act | model_retired(R11), 승인 대기 |
| L-deprecat-c02faff2ef | claude-opus-4-5-20251101, grad-project 문서에만 등장 | 사전 차단 | silent | docs_only(R11) |
| L-deprecat-b648f04d7d | claude-opus-4-5-20251101, agent-core | judge | hold | retire_after_demo(R11) |
| L-deprecat 4건 | codex와 babbage, davinci, gpt-5(감시 코드 자체의 정규식 줄) | 사전 차단 | silent | duplicate_content(2번째 시도) |
| L-calendar-d1fec3d7c4 | 캘린더 예정 작업 | 사전 차단 | silent | context_only |

codex와 babbage, davinci, gpt-5 4건은 감시 코드(`live/connectors/deprecations.py`, `judge.py`)의 모델 이름 줄이 잡힌 경우다. 1번째 시도에서 PR 초안 생성이 agent-core 실제 경로를 찾지 못해 FileNotFoundError 로 멈췄고, 2번째 시도에서 같은 내용 재수집으로 침묵 처리됐다. 이 실행 뒤 코드에 3가지를 고쳤다: 저장소 이름과 실제 경로 등록(`akg_outputs.REPO_PATHS`), 커넥터 폴더를 대조 대상에서 제외(`live.yaml exclude`), 처리 실패 때 판단 장부의 반쯤 쓴 기록 삭제(`ledger.forget_event`). 모델 이름 경계 규칙도 바꿔 gpt-5 가 gpt-5.4 줄에 붙지 않는다.

비밀값 후보 3건은 장부와 기록에 지문(SHA256)과 끝 4자리만 남았다.

## 승인과 재시작

| 승인 ID | 행동 | 결정 | 결과 |
|---|---|---|---|
| apr_f57d3ab56096 | create_pr hackathon-app, gpt-4o 를 gpt-6-luna 로 교체 | 승인(API, Idempotency-Key 사용) | 가짜 제공사 PR 101 생성(draft). 같은 키 재요청은 `Idempotent-Replayed: true` |
| apr_4af454a0cc25 | create_pr grad-project, claude-sonnet-4-5 를 claude-sonnet-5-5 로 교체 | 서버 종료 뒤 새 프로세스에서 거절 | 재시작 뒤에도 `pending`과 thread_id `watch:L-deprecat-e663b3f295:act`가 남아 있었다. 거절 뒤 억제 2026-12-20T16:33:54+09:00까지 |

거절 직후 감사 로그 사슬 검증 결과는 ok, 8줄이다. SSE 흐름에는 decision 14건과 approval_requested 2건, approval_decided 1건, source_polled 5건, audit 6건이 실렸다.
