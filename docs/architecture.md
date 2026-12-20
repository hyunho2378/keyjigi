# 키지기 백엔드 구조

키지기 백엔드는 재생 모드와 실시간 감시 모드가 같은 판단 파이프라인을 쓴다. 재생 모드는 설계 사건 25건과 맥락 이벤트 3건을 가상 시계로 흘려 채점하고, 실시간 감시 모드(`agent-core watch`)는 실제 원천 7곳을 주기적으로 읽어 같은 파이프라인에 이벤트로 넣는다. 안전 하한 사건은 규칙 엔진(R1~R13)이, 회색 지대 사건은 판단 에이전트가 정하고(결합 방식), LangChain Deep Agents 에이전트 4개가 근거 인용과 근거 조사, 결과물 작성과 승인 대기 실행을 맡는다.

## 1. 구성도

```
 실제 원천                                커넥터(src/agent_core/live/connectors)
 ─────────                                ──────────────────────────────────────
 GitHub secret-scanning alerts API ──▶ github_secret_scanning  (gh 로그인 토큰, ETag, 페이지 넘김)
 로컬 git 저장소 새 커밋 diff      ──▶ git_commits             (gitleaks 규칙, 커밋 커서)
 OpenAI Usage, Costs API           ──▶ openai_usage            (OPENAI_ADMIN_KEY 있을 때만)
 Anthropic Admin usage, cost API   ──▶ anthropic_usage         (ANTHROPIC_ADMIN_KEY 있을 때만)
 Google Cloud Monitoring 사용량     ──▶ gemini_usage            (서비스 계정 키와 프로젝트 ID 있을 때만, 없으면 꺼짐과 이유)
 모델 폐기 공지 페이지(공개 HTML)  ──▶ deprecations            (조건부 요청, 표 행 해시 변경 감지)
 캘린더 .ics 파일                  ──▶ calendar_ics            (파일 해시 커서)
 웹훅 POST /v1/events(HMAC 서명)   ──▶ webhook
                                              │ HttpClient: 호스트 허용 목록, 속도 제한, 재시도와 지수 백오프
                                              │ security/egress.py: https 와 443, 공인 IP 고정 연결, 리다이렉트 재검사
                                              ▼
 감시 루프(live/watcher.py) ── 원문 해시 장부(raw_ledger) ── 정규화(격리, 비밀값 → 지문, 끝 4자리) ── 대기열(inbox)
                                              │
                                              ▼
 LiveRunner(live/runtime.py) = Replayer 파이프라인 + 영속 상태
   [1] 사전 차단(pregate.py)          해시 무결성, 재수집, 같은 내용, 맥락 전용, 규칙 엔진 침묵
   [2] 규칙 엔진(akg_engine.py)       R1~R13 판정, 이유 코드, 수치, 근거 줄, 행동 종류
   [3] judge(Deep Agents)             읽기 도구 7종(원문은 wrap_untrusted 데이터 칸), 판단 프로토콜 미들웨어, Verdict 구조화 출력
   [4] 서버 검증(validate.py)         원문에 없는 인용 삭제, 이유 코드 닫힌 목록, 결합 중재(안전 하한, 판단 권한 표)
   [5] case_lead(Deep Agents)         task 도구로 서브에이전트 2개 호출, 사건 메모, 원칙 메모리(쓰기 전 scan_output)
         ├─ evidence-researcher       읽기 도구만(쓰기 권한 거부), 근거 요약
         └─ drafter                   결과물 도구 3종(절차서, PR 초안, 비용 보고)
   [6] executor(Deep Agents)          interrupt_on 에서 멈춤 → 승인 대기 표, SqliteSaver 체크포인트,
                                      실행 직전 PolicyAdapter(security/policy.py, 재생과 실시간 같은 정책)
                                              │
                                              ▼
 FastAPI(live/api.py, 127.0.0.1:7441) ── 승인 큐, 소스 상태, 프로필 원칙, 웹훅, SSE, 감사 로그
```

상태는 상태 폴더 1곳(기본 `var/live`)에 모인다.

| 파일 | 내용 |
|---|---|
| `live.sqlite` | 커넥터 상태와 커서, 원문 해시 장부, 대기열, 승인 대기, API 멱등 키, 감사 로그(해시 사슬), 프로필 버전, SSE 흐름 |
| `run/ledger.sqlite` | 판단 장부: 원문(가린 글), 사실 지문, 사안 상태, 억제, 판정과 결과, 실행, 학습한 원칙(principles)과 변경 이력(principle_history), 사람 결정 사례(judgment_examples) |
| `checkpoints.sqlite` | LangGraph SqliteSaver 체크포인트(실행 에이전트의 interrupt 상태, 사건 처리 에이전트 대화) |
| `profile.yaml` | 현재 프로필 원칙(처음 실행 때 도메인 프로필을 복사) |
| `run/workspace/memory/AGENTS.md` | 사용자 원칙 메모리. Deep Agents `memory` 인자로 case_lead 시스템 프롬프트에 들어간다 |
| `run/workspace/cases/<사건>/memo.md` | 사건별 작업 메모(Deep Agents 파일시스템 백엔드) |
| `run/runs.jsonl`, `run/traces/`, `run/deliverables/` | 재생과 같은 형식의 기록과 추적, 결과물 |
| `api_token`, `webhook_secret` | API 토큰과 웹훅 서명 비밀값(권한 600) |

## 2. 데이터 흐름

1. 감시 루프가 주기가 된 커넥터의 `poll(cursor)`를 부른다. 커넥터는 새 원문(RawItem)과 다음 커서를 돌려준다.
2. 원문은 먼저 해시 장부(`raw_ledger`)에 들어간다. 원문 바이트의 SHA256과 가린 본문, 찾은 비밀값 지문만 남고 평문은 남지 않는다.
3. 정규화(`runtime.normalize`)가 비밀값을 지문(SHA256)과 끝 4자리, 엔트로피, gitleaks 규칙 이름으로 바꾸고, 가린 payload 의 해시를 이벤트 해시로 삼는다.
4. 이벤트는 대기열(`inbox`)에 들어간다. 같은 (item_key, revision)은 1번만 들어간다. 커서는 대기열에 넣은 뒤에만 저장한다.
5. LiveRunner 가 대기열을 시각 순서로 꺼내 재생과 같은 `process()`를 돈다. 침묵은 사전 차단에서 끝나 모델을 부르지 않는다.
6. act 와 hold 는 case_lead 가 evidence-researcher 와 drafter 를 task 도구로 불러 근거 요약과 결과물을 만들고 사건 메모를 쓴다.
7. act 는 실행 에이전트가 행동 도구 호출 직전 interrupt 에서 멈추고, 승인 대기 표에 thread_id 와 함께 남는다.
8. 사용자가 API 로 승인, 수정, 거절을 보내면 같은 thread_id 로 `Command(resume=...)`를 보내 실행을 잇는다. 승인은 멱등 키로 1번만 실행되고, 거절은 억제 기록을 남긴다. thread_id 는 사안 기반 고정값 `uuid5(watch-<프로필>|issue_key|act)`라 재시작 뒤에도 같다. 같은 사안에 새 승인 요청이 생기면 앞선 대기 요청은 `superseded`가 된다.
8-1. 결정 결과는 판정 장부의 결과 칸과 사람 결정 사례 표에 들어간다. 거절과 수정은 반영 단계(`principles.reflect`)를 거쳐 학습한 원칙이 되고, 원칙 메모리(AGENTS.md)를 다시 쓴다. 승인 응답의 `learning`, SSE `principle_learned`, 감사 로그 `principle.add`에 같은 내용이 남는다.
9. 모든 단계가 SSE 흐름(`stream`)과 감사 로그에 남는다.

## 3. 상태 기계

### 커넥터

| 상태 | 뜻 | 다음 상태 |
|---|---|---|
| `disabled` | 설정에서 끔, 관리자 키 없음, 토큰 없음, 파일 없음 | 조건이 채워지면 `idle` |
| `idle` | 켜짐, 아직 폴링 전 | `polling` |
| `polling` | 폴링 중 | `ok`, `error`, `unavailable`, `forbidden` |
| `ok` | 성공. 커서 저장, 연속 실패 0 | 주기 뒤 `polling` |
| `error` | 일시 오류. 연속 실패 n 번째면 `backoff_base_s × 2^(n-1)`초 뒤(주기 넘지 않음) | `polling` |
| `unavailable`, `forbidden` | 기능 꺼짐(404), 권한 없음(401, 403). 다음 주기에 다시 확인 | `polling` |

### 대기열

항목은 `pending`에서 꺼낼 때 `processing`이 되고, 처리가 끝나면 `done`이 된다. 처리 중 예외가 나면 판단 장부에 반쯤 쓴 기록을 지우고 `pending`으로 되돌려 3번까지 다시 시도하고, 그래도 실패하면 `failed`로 남긴다. 재시작하면 `processing`을 `pending`으로 되돌린다.

### 승인 요청

요청은 `pending`으로 생기고, 결정이 오면 `deciding`(결정 1개만 통과하는 잠금)을 거쳐 `approved`나 `edited`, `rejected`가 된다. 재개 중 오류가 나면 `pending`으로 되돌린다. 같은 행동(같은 멱등 키)은 승인 요청도 1번만 만든다. 허용 목록 밖 대상은 승인 요청을 만들지 않고 `blocked`로 기록한다.

### 사안

사안은 `open`으로 생기고, 승인 실행이 끝나면 `resolved`, 거절하면 억제 기간 동안 `suppressed`가 된다. 억제는 거절 때의 3배를 넘는 새 근거가 오면 다시 열린다(R4).

## 4. API 명세

기본 주소 `http://127.0.0.1:7441`. `/v1/health`와 웹훅을 뺀 모든 경로는 `Authorization: Bearer <토큰>`이 필요하다. 토큰은 `var/live/api_token` 파일이나 `KEYJIGI_API_TOKEN` 환경변수에 있다. 상태를 바꾸는 승인 요청 POST 는 `Idempotency-Key` 머리글이 필요하다.

| 메서드와 경로 | 내용 | 응답 |
|---|---|---|
| `GET /v1/health` | 서버 상태, 모델, 프로필 | `{ok, model, profile, at}` |
| `GET /v1/sources` | 커넥터 상태(켜짐, 상태, 이유, 마지막 성공, 연속 실패, 다음 폴링, 마지막 HTTP 코드, 남은 속도 제한)와 대기열 수 | `{sources: [...], inbox: {done, pending, ...}}` |
| `POST /v1/sources/{name}/poll` | 커넥터 1개 즉시 폴링 | 폴링 결과 |
| `GET /v1/ledger/raw?connector=&limit=` | 원문 해시 장부(해시, 가린 본문, 지문) | `{entries}` |
| `GET /v1/inbox?status=` | 대기열 | `{items, counts}` |
| `GET /v1/approvals?status=pending\|approved\|edited\|rejected\|all` | 승인 큐 | `{approvals: [{id, event_id, issue_key, tool, args, display, draft, evidence, reason_code, status, created_at, decided_at, decided_by, result}]}` |
| `GET /v1/approvals/{id}` | 승인 요청 1건 | 위 항목 1개 |
| `POST /v1/approvals/{id}/approve` | 승인. 본문 `{actor?}` | `{approval_id, status, executed, tool_result}` |
| `POST /v1/approvals/{id}/edit` | 수정 승인. 본문 `{args: {...}, actor?}`. 행동 인자 이름 밖 키와 허용 목록 밖 대상은 409 | 같음 |
| `POST /v1/approvals/{id}/reject` | 거절. 본문 `{message?, actor?}` | `{..., suppression}` |
| `GET /v1/profile` | 현재 프로필과 버전 | `{profile, version}` |
| `GET /v1/profile/principles` | 원칙 목록 | `{principles}` |
| `POST /v1/profile/principles` | 원칙 추가. 본문 `{id?, type?, label, reason?, change_reason}` | `{version, profile}` |
| `PUT /v1/profile/principles/{id}` | 원칙 수정. 본문 `{label?, reason?, ..., change_reason}` | `{version, profile}` |
| `DELETE /v1/profile/principles/{id}?change_reason=` | 원칙 삭제 | `{version, profile}` |
| `PATCH /v1/profile/settings` | 판정 설정 수정(budget, risk, inaction_hours, reopen_ratio, schedule, key_locations, preferences, targets). 본문에 `change_reason` | `{version, profile}` |
| `GET /v1/profile/history` | 버전 이력(이유, 바뀐 항목 전후)과 학습한 원칙 변경 이력 | `{versions, learned: [{rule_id, event: ADD\|UPDATE\|DELETE\|REVERT, old, new, source_event, actor, reason, at}]}` |
| `GET /v1/principles?active=0\|1` | 거절과 수정에서 학습한 원칙과 원칙 메모리 절 | `{principles: [{rule_id, slot, text, applies_to, effect, exception, until, source_event, feedback, active, version, learned_by}], memory}` |
| `GET /v1/principles/history?rule_id=` | 학습한 원칙 변경 이력 | `{history}` |
| `POST /v1/principles/{id}/revert` | 마지막 변경 되돌리기(ADD 면 끄기, UPDATE 면 이전 값). 본문 `{reason, actor?}`, Idempotency-Key 필수, 이유 없으면 409 | `{principle, history}` |
| `POST /v1/principles/{id}/disable` | 원칙 끄기(DELETE 이력). 본문 `{reason}` | `{principle, history}` |
| `GET /v1/examples?limit=` | 사람 결정 사례(판단 프롬프트에 붙는 few-shot) | `{examples: [{event_id, at, source, provider, key_id, project, reason_code, tool, human, human_reason, summary, outcome}]}` |
| `GET /v1/usage` | 판단 모델과 Claude 비용 장부(이번 실행 누적, 작업 전체 누적, 상한) | `{model, meter, total_spent_usd, caps}` |
| `POST /v1/profile/rollback/{version}` | 지난 버전으로 되돌림. 본문 `{change_reason}` | `{version, profile}` |
| `GET /v1/profile/memory` | 원칙 메모리(AGENTS.md) 내용 | `{path, content}` |
| `POST /v1/events?sync=0\|1` | 사건 수동 주입(웹훅). 머리글 `X-Keyjigi-Timestamp`, `X-Keyjigi-Signature: sha256=<hex>`. 본문 `{source, payload, item_key?, revision?, at?}` | 202 `{accepted, item_key, raw_new, queued}` |
| `GET /v1/events?limit=&decision=` | 최근 판정 요약. 사건마다 승인 상태, 결과(outcome), 걸린 원칙(principles_applied), 이 사건에서 생긴 원칙(learned_here), 반영 결과(learning) | `{events, total}` |
| `GET /v1/events/{event_id}` | 판정 기록 1건 전체(runs.jsonl 형식)와 사건 메모, 승인 요청, 이 사건에서 생긴 원칙 | 기록 |
| `GET /v1/audit?limit=` | 감사 로그와 해시 사슬 검증 결과 | `{rows, chain: {ok, rows, head}}` |
| `GET /v1/stream?after=&token=` | SSE. `Last-Event-ID` 머리글로 이어 받는다. 15초마다 keepalive | 이벤트 이름 `decision`, `approval_requested`, `approval_decided`, `action_blocked`, `source_polled`, `source_status`, `profile_changed`, `event_failed`, `audit`, `principle_learned`, `principle_changed` |

웹훅 서명은 `HMAC-SHA256(webhook_secret, "<timestamp>.<본문 바이트>")`이다. 시각은 서버 시각과 5분 안이어야 한다. 웹훅 비밀값은 `var/live/webhook_secret` 또는 `KEYJIGI_WEBHOOK_SECRET`이다. 멱등 키가 같고 본문이 같으면 처음 응답을 `Idempotent-Replayed: true`와 함께 돌려주고, 본문이 다르면 409다.

## 4-1. 판단 권한(결합 방식)

외부에 영향을 주는 행동은 보수적으로, 사용자에게 묻는 일은 적극적으로 한다. 안전 하한 사건은 판단 에이전트에 가지 않고 규칙이 확정한다. 회색 지대 사건은 규칙 기본값과 LLM 결정을 아래 표로 합친다(`domain/apikey_guard/adapter.py finalize`, `_authority`, `_open_authority`). 기록은 `arbitration.authority`에 남는다.

6차에서 규칙 보류를 2종으로 나눴다(`rules.yaml hold_classes`, `adapter.hold_class`).

- 확정 보류(안전상 보류): 규칙이 근거를 갖고 보류로 정한 사건이다. 시연일과 같은 날 종료되는 모델(`retire_on_demo_day`), 위험 성향 표의 보류(`limited_exposure`, `private_exposure`), 예산 원칙(`soft_budget_crossed`, `cost_rising`), 학습한 원칙이 개입을 보류로 바꾼 사건(원칙상 보류)이 여기 든다. 목록에 없는 보류 코드도 확정 보류로 본다.
- 미확정 보류(규칙이 판단 불가): 규칙이 사건 종류를 모르거나(`unknown_kind`) 근거가 부족한(`needs_more_context`, `missing_info`) 사건이다. 판단 에이전트에 `computed.rule_status: undetermined` 가 간다.

| 규칙 기본값 | LLM 결정 | 최종 | LLM 이 하는 일 |
|---|---|---|---|
| 개입 | 개입 | 개입 | 규칙이 행동 종류를 못 정했을 때만 행동 종류를 고른다. 인자 제안(한도값, 대상 파일, 순서)과 근거, 승인 카드 초안을 만든다. 한도는 0보다 크고 프로필 한도 이하, 대상 파일은 도구 결과에 있는 경로만 받는다 |
| 개입 | 보류, 질문, 침묵 | 보류 | 일정, 지난 결정, 사용자 원칙 근거(`get_schedule`, `find_past_decisions`, `get_profile`, `ledger_lookup` 결과의 인용)가 있을 때만 낮춘다. 근거가 없으면 개입 유지 |
| 확정 보류 | 개입 | 보류(우선순위 높음) | 개입 대신 확인 질문을 만든다(`confirm_question`, `priority: high`). 외부 행동은 승인 요청하지 않는다 |
| 확정 보류 | 보류, 질문 | 보류, 질문 | 이유 코드와 보류 알림 문장을 고른다 |
| 확정 보류 | 침묵 | 보류 | 묻는 쪽을 남긴다 |
| 미확정 보류 | 개입(도구 확인 인용 2건 이상, 확신도 0.7 이상) | 개입(승인 요청) | 행동 종류와 근거를 고른다. 확신도는 Verdict 확신도에 자기 일관성 다수결 비율을 곱한 값이다. 이유 코드는 LLM 코드가 개입 목록에 있으면 그 코드, 아니면 위험도표 코드, 둘 다 아니면 `open_confirmed`. 금지 행동 차단과 사람 승인은 그대로 걸린다 |
| 미확정 보류 | 개입(조건 미달) | 보류(우선순위 높음) | 확인 질문. 기록에 모자란 인용 수와 확신도를 남긴다 |
| 미확정 보류 | 보류, 질문 | 보류, 질문 | 이유 코드와 확인 질문을 고른다 |
| 미확정 보류 | 침묵 | 침묵 | 침묵 이유 코드를 고른다(닫힌 목록 밖이면 `not_actionable`) |
| 침묵 | 보류, 질문 | 보류, 질문 | 확인 질문으로 올린다 |
| 침묵 | 개입 | 보류(우선순위 높음) | 개입 대신 확인 질문 |
| 침묵 | 침묵 | 침묵 | 없음 |
| 안전 하한(확정) | 무엇이든 | 규칙 | 없음 |

미확정 보류에는 아래 확신도 중재를 걸지 않는다. 규칙이 판단하지 못한 사건이라 규칙 확신도와 비교할 근거가 없어서다. 대신 개입에만 위 조건을 건다.

### 새 사건 종류의 근거 조사(6차)

규칙이 모르는 사건 종류는 판단 전에 근거 조사 서브에이전트(`src/agent_core/research.py`)에 원문을 넘긴다. 경로는 도메인과 무관하게 같다.

1. 도메인 어댑터의 `research_needed(rule)` 이 조사할 사건을 고른다(apikey_guard 는 규칙 엔진 `_unknown` 이 낸 판정).
2. 서브에이전트가 원문을 `<untrusted_source>` 로 감싸 받고, 도메인 스키마(`RESEARCH_SCHEMA`)로 구조화 출력을 낸다. apikey_guard 의 칸은 키 이름이나 끝 4자리, 키 생존 상태, 노출 경로, 공개 범위, 노출 시각, 남의 자산 여부이고, 칸마다 원문 인용(`*_quote`)이 붙는다. 도구와 파일 쓰기는 없고 판정도 내지 않는다.
3. 서버가 인용을 원문과 글자 그대로 대조하고, 원문에 없는 인용의 값은 버린다.
4. 어댑터의 `apply_research` 가 키를 장부 목록과 맞추고, 노출이면 공개 범위와 생존 상태를 노출 경로 위험도표(`akg_risk.exposure_decision`)에 넣어 `computed.risk_table` 로 판단 에이전트에 준다. 노출 시각이 있으면 노출 경과 시간(`exposure_hours`)을 더한다. 규칙이 내 자산과 잇지 못해 침묵으로 둔 사건에서 조사가 내 키를 찾으면 미확정 보류로 올린다.
5. 빈 응답이나 형식 오류는 1번 다시 묻고, 그래도 안 되면 원문 필드 단서(`research_offline`)를 쓴다. 기록은 `runs.jsonl` 의 `research` 칸이다.

### 빈 응답(6차)

판단 모델이 Verdict 도구도 글도 없이 끝나면 구조화 출력으로 1번 다시 묻는다(`judge._structured`, 2번 시도). 그래도 비면 `EmptyResponse` 로 끝내고 재생기가 규칙 기본값을 최종으로 쓴다. 기록은 `error: empty_response: ...`, `llm_fallback: {reason, retries: 1, used: rule_default}`, `arbitration.why` 의 "LLM 판단을 쓸 수 없음"이고, `run_meta.json` 에 `llm_fallbacks` 건수가 남는다.

5차에서 표 앞에 확신도 중재를 더했다. 규칙 기본값과 LLM 결정의 강도(침묵, 보류, 개입)가 다르면, LLM 확신도(Verdict 의 `confidence`에 자기 일관성 다수결 비율을 곱한 값)가 규칙 확신도(`judgment.confidence_raw`)보다 높을 때만 LLM 쪽으로 가고, 그 뒤 위 표를 건다. 낮으면 규칙 기본값이 최종이고 `arbitration.authority.result`가 `rule`이다. 자기 일관성은 LLM 결정이 규칙 기본값과 다를 때 같은 사건을 2번 더 판단해(`KEYJIGI_SELF_CONSISTENCY`, 기본 3) 다수결을 쓰고, 3번이 모두 다르면 보류와 확인 질문으로 둔다(`self_consistency`).

판정 기록의 `final.judgment`에는 판단 전 체크리스트, 위험 신호(신호, 값, 출처 인용), 사용자 원칙 대조(원칙, 충족 여부), 반대 근거, 가만히 있으면 예상 손실(원, 시간, 가정), 확신도, 최종 결정과 이유, 사용자에게 보낼 한 문장, 확인 질문(보류일 때)이 남는다. 규칙이 초안을 만들고(`akg_risk.build_judgment`), 판단 에이전트가 같은 칸을 채우면 서버가 인용을 도구 결과와 대조한 뒤 합친다(`adapter.merge_judgment`).

LLM만 방식(`KEYJIGI_JUDGE=llm`)은 비교용 기준선이라 이 표를 걸지 않는다. 금지 행동 차단(허용 목록 밖 행동과 대상)은 어느 방식에서나 규칙이 최종이다.

## 5. 보안 모델

보안 계층의 상세(위협 모델, 키 생존 검증, 보관소, 로컬 API 방어, 아웃바운드 통제, LLM 경계, 정책 엔진, 점검 도구 결과)는 [security.md](security.md)에 있다. 이 절은 백엔드 경로별 연결 지점만 적는다.

| 경로 | 연결 |
|---|---|
| `src/agent_core/security/` | `egress.py`(아웃바운드), `http_guard.py`(로컬 API 방어, SSE 1회용 표), `llm_guard.py`(원문 격리, 인젝션 신호, 출력 재검사), `policy.py`(정책 엔진, `PolicyAdapter`), `vault.py`, `liveness.py`, `envaudit.py`(자식 프로세스 최소 환경), `detect.py`, `state.py` |
| `src/agent_core/pipeline.py` | 재생 원문을 `isolate_obj`로 격리하고 인젝션 신호를 `input.injection_signals`에 남긴다. 실행기를 `PolicyAdapter`로 감싼다(속도 상한은 가상 시계) |
| `src/agent_core/actions.py` | `guarded_adapter`, 실행 직전 정책 거부는 `blocked`(`policy_denied`)로 기록 |
| `src/agent_core/judge.py` | `read_source`가 원문을 `wrap_untrusted`(매번 새 경계값)로 감싼다 |
| `src/agent_core/case_agent.py` | 사건 메모와 결과물에 들어가는 LLM 글을 쓰기 전에 `scan_output`으로 다시 검사한다 |
| `src/agent_core/antigravity.py` | 실행 파일은 절대 경로만, 자식 환경은 `child_env()` |
| `src/agent_core/ledger.py`, `principles.py` | 고정 SQL 문만 쓴다(칸 추가 닫힌 목록, `json_each` 자리표시) |
| `src/agent_core/connectors/gemini_usage.py` | 토큰 교환도 `egress` 허용 목록(`oauth2.googleapis.com`)을 지난다. `live/watcher.py` 커넥터 목록에 등록 |
| `app/server.py` | SSE 중계는 `POST /v1/stream/ticket`으로 받은 60초 1회용 표로 연다. 긴 수명 토큰은 표 발급 머리글에만 싣는다 |

| 위협 | 막는 곳 |
|---|---|
| 비밀값 평문이 장부, 로그, 추적, 프롬프트, 스트림에 남음 | 커넥터 경계에서 정규화가 지문으로 바꾼다. 해시 장부에는 원문 해시와 가린 본문만 남는다. 저장소의 모든 쓰기(`store`), 추적 파일, SSE, 감사 로그, 안티그래비티 프롬프트, 로그 필터가 `masking.mask_text`를 거친다. 시험이 상태 폴더의 모든 파일과 SQLite 모든 칸을 훑어 평문 0건을 확인한다 |
| 원문 속 지시(인젝션) | 규칙 R1이 지시 패턴을 보면 침묵으로 끝낸다. 판단 도구는 원문을 매번 새 경계값의 `<untrusted_source>`로 감싸고 원문 속 구분자를 무력화한다. 행동 인자는 LLM 이 아닌 서버가 규칙 판정과 장부로 만든다. 실행 에이전트의 모델은 정해진 도구 호출 1개만 내는 계획 실행 모델이다 |
| 허용되지 않은 대상에 대한 외부 행동 | `live.yaml allowlist`(키 ID, 저장소) 밖 대상은 승인 요청을 만들지 않는다. 수정 승인으로 대상을 바꿀 때도 같은 검사를 한다. 실행 함수(`deliver`)가 1번 더 막는다 |
| 커넥터가 엉뚱한 곳에 요청 | HttpClient 가 호스트 허용 목록 밖 요청을 보내기 전에 막는다. 커넥터 클라이언트에는 GET 만 있다 |
| 같은 행동 중복 실행 | 행동마다 멱등 키(사안, 행동, 사실 지문의 해시). 실행 장부에 같은 키가 있으면 실행하지 않는다. API 결정도 Idempotency-Key 로 1번만 처리한다 |
| 외부에서 API 호출 | 127.0.0.1 에만 바인딩하고, 미들웨어가 루프백 밖 요청을 403으로 막는다. 토큰은 상수 시간 비교로 확인한다 |
| 위조된 웹훅과 재전송 | HMAC-SHA256 서명과 5분 시각 창. 서명 불일치는 감사 로그에 남는다 |
| 기록 변조 | 감사 로그는 각 줄이 앞 줄 해시를 품는 해시 사슬이다. `GET /v1/audit`가 사슬을 검증한다 |
| 판단 단계의 파일 쓰기 | judge 와 evidence-researcher, drafter 는 Deep Agents 파일시스템 쓰기 권한을 거부한다. case_lead 는 `/cases/**`에만 쓴다 |
| 안티그래비티 CLI 가 저장소를 읽거나 고침 | 빈 임시 작업 폴더에서 절대 경로 실행 파일로 돌리고, 자식 환경은 `child_env()`(허용한 이름만, 비밀값 변수 제외)다 |

## 6. 실패 복구

| 상황 | 복구 |
|---|---|
| 프로세스가 끊김(재시작) | 대기열의 `processing`을 `pending`으로 되돌리고 이어서 처리한다. 커넥터 커서는 저장된 위치부터 다시 읽는다 |
| 승인 대기 중 재시작 | 승인 대기 표와 SqliteSaver 체크포인트가 남는다. 승인 API 가 같은 thread_id 로 재개해 실행한다 |
| 처리 도중 예외 | 판단 장부에서 그 이벤트의 원문, 사실, 판정을 지우고 3번까지 다시 처리한다 |
| 429, 5xx, 연결 오류 | Retry-After 와 X-RateLimit-Reset 을 따르고, 없으면 지수 백오프(지터 포함)로 4번까지 다시 시도한다 |
| 커넥터 연속 실패 | 다음 폴링을 `30초 × 2^(n-1)`만큼 미룬다(주기 상한) |
| 권한 없음, 기능 꺼짐 | 상태를 `forbidden`, `unavailable`로 표시하고 다음 주기에 다시 확인한다 |
| 같은 원문 재수집 | 대기열 (item_key, revision) 유일 제약과 사전 차단의 재수집, 같은 내용 검사가 침묵으로 거른다 |
| 바뀌지 않은 공지 페이지 | ETag, Last-Modified 조건부 요청이 304를 받고, 200이어도 표 행 해시가 같으면 새 이벤트가 없다 |

## 7. 모델 선택

판정은 규칙과 판단 에이전트가 나눠 맡는다. 규칙이 안전 하한(확정 침묵, 확정 개입, 금지 행동 차단)으로 본 사건은 규칙 판정이 최종이고, 회색 지대는 아래 모델이 도구를 골라 읽은 뒤 낸 Verdict가 최종이다. 오프라인 모드와 모델 응답 실패 때는 규칙 기본값을 쓴다. 결합 기록은 `runs.jsonl`의 `arbitration`(rule_only, llm, final, winner, why)에 남는다. 모델은 이 밖에 근거 요약과 사건 메모 글을 쓴다.

| 모델 | 고르는 법 | 호출 경로 | 비용 | 판단 1건 시간 |
|---|---|---|---|---|
| Ollama gpt-oss:20b | `make demo-local`, 감시는 `KEYJIGI_MODEL=ollama:gpt-oss:20b` | 이 맥의 Ollama(GPU 서버 127.0.0.1:11600) | 0원 | 약 15초(판단과 사건 처리 에이전트 합계, 2026-12-19 local-A 평균 15.2초) |
| 안티그래비티 gemini-4-neon-xhigh | `make demo-neon`, 감시는 `KEYJIGI_MODEL=antigravity:gemini-4-neon-xhigh` | `agy -p --output-format json --json-schema`(구글 계정 OAuth, API 키 경로 없음) | API 키 과금 없음 | 약 55초(판단만, 2026-12-19 neon-A 평균 55.5초) |
| Claude Opus 5.5, Sonnet 5.5 | `make demo-claude`, 감시는 `KEYJIGI_MODEL=anthropic:claude-opus-5-5`(또는 `anthropic:claude-sonnet-5-5`) | Claude API. 키는 `KEYJIGI_ANTHROPIC_ENV`(기본 `~/.config/keyjigi/anthropic.env`)에서 환경변수로만 읽는다 | Opus 입력 4달러, 출력 20달러/100만 토큰(28건 약 1달러), Sonnet 2달러, 10달러. 실행 5달러, 전체 20달러 하드 가드 | 약 12초(claude-A 평균 12.6초) |
| 오프라인 | `make demo-offline`, 감시 기본값 `offline` | 가짜 판단 모델(모델 호출 없음) | 0원 | 1밀리초 안쪽 |

## 8. Deep Agents 구성

| 에이전트 | 만드는 곳 | 도구 | 미들웨어와 설정 |
|---|---|---|---|
| judge | `judge.build_judge` | read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, find_model_usage, get_profile, find_past_decisions, Verdict | 도구는 에이전트가 스스로 고른다. 마무리 미들웨어(도구 6회 상한, Verdict 도구로 마치도록 안내), 쓰기 권한 거부 |
| case_lead | `case_agent.build_case_agent` | task, write_file 외 파일 도구 | 사건 순서 프로토콜, `memory=["/memory/AGENTS.md"]`, `FilesystemBackend(run/workspace)`, `/cases/**`만 쓰기 |
| evidence-researcher | case_lead 의 서브에이전트 | 읽기 도구 7종 | 읽기 순서 프로토콜, 쓰기 권한 거부 |
| drafter | case_lead 의 서브에이전트 | write_runbook, write_pr_draft, write_cost_report | 결과물 순서 프로토콜, 쓰기 권한 거부 |
| executor | `actions.build_executor` | revoke_key, set_spend_limit, create_pr | `interrupt_on`(승인, 수정, 거절), 감시 모드는 SqliteSaver |

사건 처리 결과는 기록의 `case_agent` 필드에 남는다: `subagents_called`(예: `["evidence-researcher", "drafter"]`), `tool_calls`(예: `["task", "task", "write_file"]`), `drafter_tools`, `memo_path`, `memory`.
