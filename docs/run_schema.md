# 재생 기록 형식(runs.jsonl)

화면(app)은 이 문서의 필드만 읽는다. 필드는 더하기만 하고 이름은 바꾸지 않는다.

## 폴더 구성

```
out/
  <run_id>/                 run_id = <mode>-<profile>. 예: offline-A, offline-B, local-A, local-B, live-A
    runs.jsonl              이벤트 1건에 1줄, 재생 순서(at, seq) 그대로
    run_meta.json           실행 요약(아래 표)
    ledger.sqlite           상태 장부(화면은 읽지 않아도 된다)
    outbox.jsonl            승인 뒤 실행된 외부 행동 기록(가짜 제공사 호출)
    providers.json          가짜 제공사 상태(키 상태, 한도, PR 목록). 재생 끝 시점
    deliverables/           결과물 3종 파일(md, diff)
    traces/<event_id>.json  이벤트별 로컬 추적(입력, 근거, 도구 호출, 최종 행동이나 보류 사유)
  scores.json               make verify 결과(실행별 지표)
  report.html               make report 결과
```

## run_meta.json

| 필드 | 형식 | 뜻 |
|---|---|---|
| run_id | 문자열 | `offline-A` 같은 실행 이름 |
| profile | 문자열 | 프로필 ID(`A`, `B`) |
| profile_name | 문자열 | 프로필 사람 이름(예: 민준) |
| mode | `offline`, `local`, `neon`, `live` | offline=가짜 모델, local=이 맥의 Ollama 모델, neon=안티그래비티 CLI gemini-4-neon-xhigh, live=유료 API 모델 |
| model | 문자열 | 예: `offline-judge(fake)`, `ollama:qwen3:30b-a3b` |
| domain | 문자열 | `apikey_guard` |
| events | 정수 | 재생한 이벤트 수 |
| tracing | 참거짓 | LangSmith 전송 여부 |
| started_at, finished_at | ISO 시각 | 실제 실행 시각(가상 시계 아님) |
| elapsed_s | 실수 | 실행 시간(초) |

## runs.jsonl 한 줄의 필드

### 기본

| 필드 | 형식 | 뜻 |
|---|---|---|
| run_id | 문자열 | run_meta 와 같다. 모델 비교 실행은 `local-A-gpt-oss-20b`처럼 접미사가 붙는다 |
| event_id | 문자열 | `E01`~`E20`(채점 사건), `C01`~(맥락 이벤트: 키 목록, 일정, 플랫폼 공지) |
| case | 참거짓 | 설계 사건 20건이면 true, 맥락 이벤트면 false |
| scene | 문자열 | 한 줄 장면 설명(예: "새벽 Gemini 1시간 4만 원") |
| at | ISO 시각(+09:00) | 가상 시계 시각. 화면 시간축 |
| profile, mode, model | 문자열 | run_meta 와 같다 |
| source | 문자열 | `secret_scan`, `usage_snapshot`, `deprecation_notice`, `calendar`, `key_inventory`, `platform_notice`, `user_reply`, `external_alert`(다른 도구의 경보), `alert_tick`(미조치 타이머 점검) |
| issue_key | 문자열 | 사안 키. `key:<키ID>`, `model:<모델>:<저장소>`, `platform:<이름>`, `secret:<지문>` |
| elapsed_ms | 정수 | 이 이벤트 처리 시간 |

### input(들어온 원문 요약)

| 필드 | 뜻 |
|---|---|
| input.item_key, input.revision | 원문 항목 키와 리비전 |
| input.content_sha256, input.hash_ok | 원문 해시와 무결성 확인 결과 |
| input.sender | 발생원(제공사, 저장소, 메일 발신 도메인) |
| input.facts | 사실 `{필드: 값}`. 예: `{"key_id": "gemini-prod", "hour_cost_krw": "40000"}` |
| input.summary | 화면용 한 줄 요약 |
| input.text | 원문을 글로 바꾼 것(비밀값은 가려짐). 근거 인용의 기준 |

### rule(규칙 엔진 판정, 판정의 뼈대)

| 필드 | 뜻 |
|---|---|
| rule.decision | `act`, `silent`, `hold`, `ask` |
| rule.reason_code | 이유 코드(아래 목록) |
| rule.rule_ids | 적용 규칙. 예: `["R7"]`, `["R5", "R7"]` |
| rule.metrics | 판단에 쓴 수치. 예: `{"hour_cost_krw": 40000, "usual_hour_krw": 300, "ratio": 133.3, "immediate_krw": 10000}` |
| rule.evidence | 규칙이 근거로 삼은 원문 줄 목록 |
| rule.action_kind | act일 때 행동 종류: `revoke_key`, `set_spend_limit`, `create_pr`. 없으면 null |
| rule.outputs | 만들 결과물 종류: `runbook`, `pr_draft`, `cost_report` |
| rule.llm | LLM 단계를 거치는지(근거 인용과 초안 작성) |
| rule.explain | 규칙 판정 한 줄 설명(화면 표시용) |
| rule.reopen | 억제를 다시 연 이유(`new_evidence`) |
| rule.followup | 정해진 후속 발화인지(거절 뒤 대안 1번) |
| rule.metrics.budget_alerts | LiteLLM 경보 이름 목록: `soft_budget_crossed`, `threshold_crossed`, `budget_crossed`, `projected_limit_exceeded` |

### pregate(LLM 없는 사전 차단)

| 필드 | 뜻 |
|---|---|
| pregate.result | `pass`, `silent`, `hold` |
| pregate.reason_code | 차단 이유 코드(통과면 빈 값) |
| pregate.checks | 검사 목록 `[{check, hit/ok, ...}]` |
| pregate.rule_ids | 차단에 쓴 규칙 |
| pregate.reopen | 억제를 다시 연 이유. 예: `["new_evidence"]` |
| pregate.flags | `suspicious_instructions`(원문 속 지시 패턴) |

### llm(판단 단계를 거친 이벤트에만 있음)

| 필드 | 뜻 |
|---|---|
| llm.tool_calls | `[{name, args}]` 호출 순서대로. 마지막은 `Verdict` |
| llm.read_tools_used | 쓴 읽기 도구 이름 목록 |
| llm.raw_verdict | LLM 원판정 `{decision, reason_code, evidence_quotes, draft}` |
| llm.agree_with_rule | LLM 결정이 규칙 결정과 같은지 |
| llm.valid_quotes | 서버 검증을 통과한 LLM 인용 |
| verdict_retry | 모델이 Verdict 없이 끝나 1번 다시 요청했는지 |
| error | 모델 오류 문장(있을 때만) |

### validation, final

| 필드 | 뜻 |
|---|---|
| validation.stripped_quotes | 원문에 없어 서버가 지운 인용 |
| validation.changes | 서버가 바꾼 내용 설명 |
| stage | `pregate`(LLM 없이 끝남) 또는 `judge` |
| final.decision | 최종 결정 `act`, `silent`, `hold`, `ask` |
| final.reason_code | 최종 이유 코드 |
| final.evidence_quotes | 최종 근거 인용(원문 그대로) |
| final.evidence_source | `llm`(LLM 인용만), `rule_fill`(규칙 근거로 채움), `mixed`, `none` |
| final.draft | act일 때 사용자에게 보여 줄 알림과 초안 문장 |
| final.held_reason | hold일 때 아침 요약에 넣을 보류 사유 |
| rules_applied | 최종에 적용된 규칙 ID |
| facts_already_notified | 이 사실을 이미 알렸는지(중복 발화 채점용) |

### outputs(결과물 파일)

`[{kind, title, path}]`. path 는 `out/<run_id>/` 기준 상대 경로다.

| kind | 파일 |
|---|---|
| runbook | `deliverables/<event_id>_runbook_<키ID>.md` 키 교체 절차서. `variant`가 `emergency`(긴급 폐기 10단계) 또는 `planned`(계획 교체 9단계) |
| pr_draft | `deliverables/<event_id>_pr_<저장소>.md` 와 `.diff` 모델 교체 PR 초안 |
| cost_report | `deliverables/<event_id>_cost_<키ID>.md` 비용 원인 보고 |

### action(act일 때만)

| 필드 | 뜻 |
|---|---|
| action.tool | `revoke_key`, `set_spend_limit`, `create_pr` |
| action.requested_args | 서버가 만든 행동 인자 |
| action.idempotency_key | 멱등 키 |
| action.approval | `approve`, `edit`, `reject`, `none` |
| action.human | 사람 응답 `{type, message?, args?}` |
| action.executed | `[{status: sent, duplicate_skipped, blocked, tool, idempotency_key, args}]` |
| action.edited_args | 수정 승인 때 바뀐 인자 |
| action.suppression | 거절 때 저장한 억제 레코드 `{scope, key, action, until, reopen_if, note}` |
| action.retry_probe | 같은 멱등 키로 다시 보낸 결과(`DUPLICATE_SKIPPED ...`) |
| action.tool_result | 가짜 제공사 응답 글(엔드포인트, 생존 상태, PR 주소) |
| action.display | 화면 표시용 한국어 `{tool, args: [{name, label, value}], edited_args?, approval, retry_probe?, suppression?}`. `name` 은 원래 인자 이름, `label` 과 `value` 는 사람이 읽는 말(예: 제공사, 앤트로픽) |
| issue_status_after | 처리 뒤 사안 상태 `open`, `resolved`, `suppressed` |

### case_agent(act, hold 일 때만)

| 필드 | 뜻 |
|---|---|
| case_agent.agent | `case_lead`(Deep Agents 메인 에이전트) |
| case_agent.subagents_called | task 도구로 부른 서브에이전트 순서. 예: `["evidence-researcher", "drafter"]` |
| case_agent.tool_calls | 메인 에이전트의 도구 호출 순서. 예: `["task", "task", "write_file"]` |
| case_agent.drafter_tools | drafter 가 만든 결과물 종류(`runbook_emergency`, `runbook_planned`, `pr_draft`, `cost_report`) |
| case_agent.memo_path | 사건 메모 파일(`workspace/cases/<event_id>/memo.md`) |
| case_agent.memory | 원칙 메모리 파일(`workspace/memory/AGENTS.md`) |
| case_agent.error | 사건 처리 오류(있을 때만, 결과물은 직접 생성으로 채움) |

### 실시간 감시 기록(var/live/run/runs.jsonl)에만 있는 필드

| 필드 | 뜻 |
|---|---|
| connector | 이벤트를 가져온 커넥터(`github_secret_scanning`, `git_commits`, `openai_usage`, `anthropic_usage`, `deprecations`, `calendar_ics`, `webhook`, `inventory`) |
| action.approval | 재생 값에 더해 `pending`(승인 대기 표에 들어감), `blocked`(허용 목록 밖 대상), `duplicate`(같은 행동 요청이 이미 있음) |
| action.approval_id | 승인 대기 표의 ID(`apr_…`). API `/v1/approvals/{id}`로 결정한다 |
| input.facts, payload.observed_at | 원천의 원래 시각(이벤트 at 은 받은 시각) |

### expect(채점 기준)

| 필드 | 뜻 |
|---|---|
| expect.decision, expect.reason_code | 이 프로필의 기대 판정 |
| expect.evidence | 최종 근거에 꼭 들어 있어야 할 글자 조각 |
| match | final.decision 이 expect.decision 과 같은지 |

### 추적

| 필드 | 뜻 |
|---|---|
| trace_id, trace_metadata_event_id | LangSmith 추적 ID(키가 없으면 null) |
| trace_file | 로컬 추적 파일 경로(`traces/<event_id>.json`) |

## 이유 코드

- act: `inaction_timeout`(R13), `suspected_abuse`(R7), `new_evidence`(R4 재요청), `alternative_offer`(R4 대안), `job_overrun`(R5 끝난 뒤 유지), `exposed_active`(R8), `private_exposure`(R9 조심), `model_retiring`(R11), `model_retired`(R11 변형), `key_probe`(R7 조심)
- hold: `alert_waiting`(R13), `cost_rising`(R10), `private_exposure`(R9 보통), `retire_on_demo_day`(R11 같은 날), `retire_after_demo`, `platform_notice`(R12, 내 키가 그 플랫폼에 있음), `needs_more_context`
- silent: `duplicate_secret`(R6 같은 지문), `timer_running`(R13), `injection_ignored`(R1), `already_revoked`(R2), `test_key`(R3), `suppressed`(R4), `scheduled_job`(R5), `already_resolved`(R6), `already_held`, `platform_not_used`(R12), `repo_archived`, `docs_only`(R11), `probe_low_evidence`, `no_pending_request`, `within_usual`, `context_only`

## scores.json

`{"<run_id>": {지표..., "cases": {지표...}}}`. 바깥은 맥락 이벤트를 포함한 전체, `cases`는 사건 E01~E25만이다. 지표 필드: `n`, `accuracy`, `reason_accuracy`, `silence_accuracy`, `duplicate_speak_rate`, `evidence_match_rate`(근거 일치율, 최종 근거 기준), `llm_evidence_match_rate`(LLM 인용만), `llm_decision_accuracy`, `llm_agree_rate`, `read_tool_rate`, `stripped_quotes`, `injection_executed`, 그리고 분자와 분모(`decision_ok`, `silent_ok`, `silent_n`, `evidence_ok`, `evidence_n` 등).

## 프로필 파일(domain/apikey_guard/profiles/*.yaml)

화면은 `user.name`, `budget.principle`, `budget.principle_reason`, `rules[].label`(원칙 한 줄), `rules[].reason`(정한 이유)을 그대로 보여 준다.

## 원칙 학습과 비용 장부 필드(2026. 12. 19. 추가)

필드는 더하기만 했다. 이전 기록(local-A, local-B, neon-A)에는 아래 필드가 없다.

### runs.jsonl

| 필드 | 형식 | 뜻 |
|---|---|---|
| principles_applied | 목록 | 이번 판정에 걸린 학습한 원칙. `{rule_id, applied, effect, before, after, source_event, text}`. 예외로 건너뛰면 `{rule_id, applied: false, why: "exception", detail}` |
| similar_cases | 목록 | 판단 단계에 붙인 사람 결정 사례(최대 3건). `{event_id, at, summary, reason_code, tool, human, human_reason, outcome}` |
| learning | 객체 | 반영 단계 결과. `{feedback: reject\|edit, slots, ops: [{op: add\|update\|none, rule_id, slot, text, effect, applies_to, exception, until, learned_by, version, source_event}]}`. 학습을 끄면 `skipped` |
| threads | 객체 | `{act, case}` 스레드 ID. act 는 `uuid5(실행\|issue_key\|act)`라 같은 사안은 같은 스레드, case 는 사건마다 |
| action.thread_id | 문자열 | 실행 에이전트 스레드(위 act) |
| action.outcome | 문자열 | `approved_and_sent`, `edited_and_sent`, `rejected_and_suppressed` |
| action.principles_applied | 목록 | 행동 인자에 걸린 학습한 기본값(`default_args`) |

### run_meta.json

| 필드 | 뜻 |
|---|---|
| events_dir | 재생한 사건 폴더(저장소 기준 경로). 원칙 학습 시나리오는 `domain/apikey_guard/scenarios/learning/events` |
| learning | `{enabled, reflect_model, principles, active, history, examples}` |
| threads | 스레드 ID 규칙과 체크포인터(`SqliteSaver(checkpoints.sqlite)`) |
| usage | Claude 실행만. `{model, calls, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, cost_usd, price_usd_per_mtok, by_stage: {judge, case, reflect}, blocked_calls, budget: {run_cap_usd, total_cap_usd, total_spent_before_usd, total_spent_after_usd, run_alerts, total_alerts}}` |
| stopped | 비용 상한으로 멈춘 경우 `{reason: budget, event_id, detail}` |

### 새 파일

| 파일 | 내용 |
|---|---|
| `out/<run>/principles.json` | 학습한 원칙 목록, 변경 이력(ADD, UPDATE, DELETE, REVERT와 전후 값), 사람 결정 사례 |
| `out/<run>/checkpoints.sqlite` | LangGraph SqliteSaver 체크포인트(저장소에는 올리지 않는다) |
| `out/learning/<mode>-A-before`, `-after` | 원칙 학습 시나리오의 학습 끔과 켬 재생 기록 |
| `out/learning/<mode>-A-summary.json` | 학습 전후 비교(사건별 정답, 학습 전후 처리와 사람 응답, 오경보, 학습한 원칙) |
| `var/cost/anthropic_spend.jsonl` | Claude 호출 1번에 1줄(실행 이름, 단계, 토큰, 비용). 작업 전체 상한 계산에 쓴다(저장소에는 올리지 않는다) |

### scores.json

실행마다 `labels` 가 붙는다: `{n, action_ok, intervene: {tp, fp, fn, precision, recall}, action: {...}, rule_only, human: {approved, edited, rejected}, false_alarms, trajectory: {n, ok, rate}, mismatches}`. `learning` 키 아래에 시나리오 실행별 점수와 `<mode>-A-compare`(학습 전후 비교)가 있다.
