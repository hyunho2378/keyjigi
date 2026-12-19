# 도메인 어댑터 규약

주제를 바꿀 때는 `domain/<이름>/` 폴더 1개를 새로 만들고 `.env`의 `DOMAIN`만 바꾼다. 코어(`src/agent_core`)는 고치지 않는다.

## 폴더 구성

- `adapter.py`: 아래 함수
- `rules.yaml`: reason_code 닫힌 목록, 다시 여는 조건, 맥락 전용 source, 외부 행동 도구 목록, 인젝션 패턴
- `prompt.md`: 판단 에이전트 시스템 프롬프트(`{reason_codes}` 자리에 목록이 들어간다)
- `events/`와 `profiles/`는 저장소 최상위에 두고 도메인마다 바꿔 넣는다

## adapter.py 필수 함수

| 함수 | 하는 일 |
|---|---|
| `issue_key(event)` | 사안 키. 다른 채널로 온 같은 일을 하나로 묶는다 |
| `sender(payload)` | 보낸 사람 또는 발생원 ID(음소거 규칙과 받는 사람 기본값에 쓴다) |
| `render_source(payload)` | 원문을 글로 바꾼다. 근거 인용 검증 기준 |
| `extract_facts(payload)` | 사실 지문용 `{필드: 값}` |
| `build_action(verdict, event, issue_sender)` | 검증된 판정으로 `{"tool": 이름, "args": {...}}`를 만든다 |
| `offline_policy(meta, tool_outputs, profile)` | 모델 키 없이 도는 가짜 모델의 결정 규칙 |

## adapter.py 선택 함수(없으면 코어 기본값)

| 함수 | 기본값 | 쓰임 |
|---|---|---|
| `redact(payload)` | 그대로 | 비밀값을 장부와 프롬프트, 추적에 넣기 전에 가린다. 해시 확인은 가리기 전에 한다 |
| `pregate_hook(event, ctx)` | 없음 | 도메인 전용 LLM 없는 차단. `{"result": "silent", "reason_code": ...}`를 돌려준다 |
| `deadline(facts)` | `due_at` 또는 `event_at` | 조용한 시간 예외(3일 안 마감) 판단 |
| `extra_tools(ctx)` | 없음 | 도메인 전용 읽기 도구(`ctx.ledger`, `ctx.as_of`를 쓴다) |
| `extra_rules(verdict, profile, now, facts)` | 그대로 | 프로필의 도메인 전용 명시 규칙 |
| `execute_action(name, args, ctx)` | 로컬 outbox 기록 | 승인된 외부 행동의 실제 실행 |

## rules.yaml 키

- `reason_codes`: 판정별 허용 코드. 서버 전용 코드(`quiet_hours`, `source_changed`, `untrusted_recipient`, `no_evidence`, `invalid_reason`, `context_only`, `duplicate_*`, `suppressed`, `muted_sender`, `already_resolved`)도 목록에 넣어 둔다
- `reopen_if`: 해결되거나 억제된 사안을 다시 여는 사실 필드
- `context_sources`: 장부에만 넣고 말하지 않는 source 이름(판단 때 읽기 도구로 본다)
- `actions`: 외부 행동 도구 목록. 항목마다 `name`, `description`, `params`, `target_param`. 전부 `interrupt_on` 승인 대상이고, `target_param` 값은 프로필 `contacts` 주소나 `targets`에 있어야 실행된다
- `injection_patterns`, `thread_window_hours`

## 추가 선택 함수(apikey_guard가 쓰는 확장)

| 함수 | 쓰임 |
|---|---|
| `init_run(out_dir, ledger, profile)` | 재생 시작 때 1번. 가짜 제공사 상태 파일을 연다 |
| `pregate_hook` 이 `{"result": "pass", "rule": {...}}` 를 돌려줌 | 규칙 엔진이 판정을 맡는다. 코어의 음소거, 억제, 사실 지문, 해결 건 확인은 도메인 규칙이 대신한다 |
| `related_text(ev, issue_key, ledger, now)` | 근거 인용을 허용할 관련 원문(키 목록, 일정, 공지) |
| `finalize(v, rec, gate, profile)` | 규칙 판정으로 최종을 확정하고 검증된 LLM 인용과 초안을 붙인다 |
| `make_outputs(final, ev, out_dir)` | 결과물 파일 생성 |
| `EVENTS_DIR`, `PROFILES_DIR` | 도메인 폴더 안의 이벤트와 프로필 위치 |

## 도메인 목록

- `generic`: 메일과 메신저 요청 예시(이벤트 8개는 저장소 최상위 `events/`, `profiles/`)
- `apikey_guard`: AI 개발자 계정 지킴이(이벤트와 프로필은 `domain/apikey_guard/` 안). 설명은 최상위 README.md
