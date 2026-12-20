# 키지기 보안 설계

키지기는 사용자의 API 키를 맡아 생존 여부를 확인하고, 노출 경보와 비용 급증에 맞춰 폐기와 한도 조정을 제안한다. 그래서 보안 계층은 4개 원칙을 지킨다. 키 값은 보관소 밖으로 나가지 않는다. 남의 키에는 요청을 보내지 않는다. 외부 원문은 데이터로만 다룬다. LLM 이 낸 행동은 정책 엔진을 지나야만 실행된다.

위협별 대응과 시험 이름은 `docs/threat_model.md`에 있다.

## 1. 구성

| 모듈 | 위치 | 맡는 일 |
|---|---|---|
| 보관소 | `src/agent_core/security/vault.py` | macOS 키체인(`security -i` 표준 입력) 저장, 키체인을 못 쓰면 0600 파일(폴더 0700). 이름표로만 부른다 |
| 생존 검증 | `src/agent_core/security/liveness.py` | 등록한 내 키만 읽기 전용 모델 목록 GET 으로 살아 있음, 죽음, 확인 불가를 가른다. 폐기는 요청 수락과 실제 죽음을 따로 적는다 |
| 아웃바운드 통제 | `src/agent_core/security/egress.py` | https 와 허용 호스트, 443 포트만. 연결 직전 DNS 결과가 모두 공인 IP 인지 보고 그 IP 로 고정 연결한다. 리다이렉트마다 다시 검사한다 |
| 로컬 API 방어 | `src/agent_core/security/http_guard.py` | 루프백 클라이언트, Host, Origin, Sec-Fetch-Site, JSON 전용 쓰기, 속도 제한, 본문 크기, 보안 헤더, 응답 DLP, 토큰 회전과 잠금, 웹훅 서명과 nonce, SSE 1회용 표 |
| LLM 경계 | `src/agent_core/security/llm_guard.py` | 역할 구분자 무력화, 보이지 않는 글자 제거, 경계값을 매번 새로 뽑는 데이터 칸, 인젝션 신호 7종류, 출력 비밀값과 외부 링크 재검사 |
| 정책 엔진 | `src/agent_core/security/policy.py` | 도구 닫힌 목록, 인자 이름 정확 일치, 인자별 형식, 허용 목록, 비밀값과 인젝션 거부, 도구별 1시간 실행 상한 |
| 환경 점검 | `src/agent_core/security/envaudit.py` | 환경변수 노출(이름과 종류만 보고), 자식 프로세스 최소 환경, 비밀 파일 권한 |
| 판별 보조 | `src/agent_core/security/detect.py` | 섀넌 엔트로피, 순서 문자열과 틀 값과 자리표시 값 거르기, 가린 표기 |
| 보안 상태 | `src/agent_core/security/state.py` | `security.sqlite`(0600): 검증 기록, 폐기 추적, nonce |
| 명령 | `src/agent_core/security/__main__.py` | `python -m agent_core.security add-key`, `verify`, `revoke-record`, `revoke-confirm`, `rotate-token`, `env-audit`, `plain-scan` |

실시간 감시 쪽 연결 지점은 다음과 같다.

| 연결 지점 | 위치 | 내용 |
|---|---|---|
| 정규화 | `live/runtime.py normalize` | 커넥터 원문을 `isolate_obj`로 격리한 뒤 가린다 |
| 수집 | `live/watcher.py ingest`, `live/api.py webhook` | 인젝션 신호를 감사 로그 `input.injection_signal`에 남긴다 |
| 계획 | `live/runtime.py act` | 승인 요청 전에 정책 검사. 거부면 `blocked`와 감사 로그 `action.denied` |
| 수정 승인 | `live/runtime.py _resume` | 사람이 바꾼 인자도 정책 검사. 거부면 409 |
| 실행 직전 | `live/runtime.py` 의 `PolicyAdapter(adapter, policy)` | 제공사 호출 바로 앞에서 정책과 속도 상한을 1번 더 건다 |
| 승인 카드 | `live/runtime.py act` | LLM 초안과 근거 인용을 `scan_output`으로 다시 가린다 |
| HTTP 클라이언트 | `live/http.py HttpClient` | `check_url`을 요청 전에, `safe_transport`를 전송에 쓴다 |
| git 커넥터 | `live/connectors/git_commits.py _git` | 자식 프로세스 최소 환경, `core.fsmonitor`와 `core.pager` 끄기 |
| 저장소 | `live/store.py update_connector` | 칸 이름을 닫힌 목록으로만 받는다 |
| API | `live/api.py` | 보안 미들웨어, `/v1/keys`, `/v1/security/*`, `/v1/stream/ticket` |

재생 경로와 판단, 사건 처리, 화면 서버의 연결 지점은 다음과 같다.

| 연결 지점 | 위치 | 내용 |
|---|---|---|
| 재생 정규화 | `pipeline.py Replayer.process` | 가린 원문을 `isolate_obj`로 격리하고, 인젝션 신호를 기록 `input.injection_signals`에 남긴다 |
| 판단 원문 | `judge.py _wrap` | `wrap_untrusted`: 매번 새 경계값의 데이터 칸, 원문 속 구분자 무력화 |
| 재생 실행 직전 | `pipeline.py` 의 `guarded_adapter`(`actions.py`) | 재생 실행기도 `PolicyAdapter`를 지난다. 속도 상한은 가상 시계로 잰다. 거부는 `blocked`(`policy_denied`)로 남고 실행하지 않는다 |
| 사건 메모와 결과물 | `case_agent.py _memo`, `make_draft_tools` | 메모 본문과 결과물에 들어가는 LLM 글(초안, 근거 인용, 이유)을 쓰기 전에 `scan_output`으로 다시 검사한다. 고친 건수는 `case_agent.output_scan`에 남는다 |
| 안티그래비티 CLI | `antigravity.py _run` | 실행 파일은 절대 경로의 실제 파일만(`_exe`), 자식 환경은 `child_env()` |
| 판단 장부 | `ledger.py`, `principles.py` | 고정 SQL 문만 쓴다. 칸 추가는 닫힌 목록의 고정 문, 키 목록은 `json_each(?)` 자리표시 1개 |
| Gemini 사용량 | `connectors/gemini_usage.py`, `live/watcher.py REGISTRY` | 토큰 교환도 `check_url`과 고정 연결 opener(`oauth2.googleapis.com`)를 지난다. openssl 은 절대 경로와 `child_env()`. 커넥터 목록에 등록해 키가 없으면 꺼짐과 이유를 표시한다 |
| 화면 서버 SSE 중계 | `app/server.py stream_ticket`, `live_stream` | `POST /v1/stream/ticket`(JSON, Authorization 머리글)으로 60초 1회용 표를 받아 `GET /v1/stream?ticket=`으로 연다. 손님 주소의 `token`, `ticket` 값은 버린다 |

## 2. 키 생존 3상태 검증

### 2-1. 대상

- 보관소에 `owner_confirmed=True`, `origin=user_registered`로 등록한 이름표만 검증한다. 등록은 `--mine` 확인이 있어야 된다.
- 검증 함수는 이름표만 받는다. 값을 받는 함수가 없으므로 커넥터가 찾은 남의 키(지문만 있는 값)는 검증 경로에 들어갈 수 없다. 시험 `test_unregistered_or_foreign_keys_are_never_called`가 확인한다.
- 커넥터가 찾은 값이 내 키인지 가를 때는 `Vault.owns_fingerprint(지문)`만 쓴다.

### 2-2. 엔드포인트

| 제공사 | 요청 | 인증 머리글 |
|---|---|---|
| OpenAI | `GET https://api.openai.com/v1/models` | `Authorization: Bearer` |
| Anthropic | `GET https://api.anthropic.com/v1/models?limit=1` | `x-api-key`, `anthropic-version: 2023-06-01` |
| Google | `GET https://generativelanguage.googleapis.com/v1beta/models?pageSize=1` | `x-goog-api-key`(주소 쿼리에 키를 넣지 않는다) |

모델 목록 조회는 토큰을 쓰지 않아 비용이 0원이다. 검증 전용 HTTP 클라이언트는 이 3개 호스트만 허용하고 GET 만 보낸다. 429와 5xx 는 읽기 GET 이므로 2번까지 다시 시도한다.

### 2-3. 판정

| 상태 | 조건 |
|---|---|
| alive | 200 |
| dead | 401, 또는 오류 종류가 `authentication_error`, `invalid_api_key`, `API_KEY_INVALID`, `API_KEY_EXPIRED` |
| unknown | 403 권한 오류, 429, 5xx, 400 요청 오류, 연결 오류, 아웃바운드 차단 |

확인 불가를 죽음으로 세지 않는다. 응답 본문은 저장하지 않고 오류 종류 1개만 이유 칸에 남긴다.

### 2-4. 폐기 2단계 재검증

| 단계 | 기록 | 다음 |
|---|---|---|
| `revoke_requested` | 제공사가 폐기 요청을 받아들임(`accepted=1`, 제공사 HTTP 코드) | 재검증 |
| `revoke_pending_still_alive` | 재검증에서 키가 아직 alive | 간격을 2배씩 늘려 다시 검증 |
| `revoke_unconfirmed` | 재검증이 unknown | 다시 검증 |
| `revoked_confirmed` | 재검증이 dead. `confirmed_at` 기록 | 사안 닫기 |
| `revoke_rejected` | 제공사가 요청을 거절 | 재검증 거부 |

API 는 `POST /v1/keys/{이름표}/revocation`(1단계), `POST /v1/keys/{이름표}/revocation/confirm`(2단계)이다.

### 2-5. 실제 키 검증 1회

- 대상: `~/.config/keyjigi/` 아래 개인 키 파일(파일 권한 0600 확인). 이름표 `anthropic-main`로 임시 상태 폴더의 보관소에 등록했다. 이 실행 환경은 키체인 쓰기가 막혀 있어 보관소가 0600 파일로 대신했다.
- 명령: `python -m agent_core.security --state-dir <임시> verify --label anthropic-main`
- 결과(2026. 12. 19. 17:47:40 KST): `state=alive`, `http_status=200`, `reason=ok`, 엔드포인트 `https://api.anthropic.com/v1/models`.
- 뒤처리: `plain-scan`으로 `src`와 `tests`, `docs`, `domain`, `out`을 훑어 평문 0건을 확인했고, `remove-key`로 보관소 파일을 덮어쓴 뒤 지웠다. 출력과 로그, 커밋에는 키 값과 끝 4자리가 없다.

## 3. 비밀값 보관

- 키체인 저장은 `security -i`에 `add-generic-password` 줄을 표준 입력으로 넘긴다. 값이 명령 인자에 없어 `ps`에 보이지 않는다. 시험 `test_keychain_value_never_in_argv`.
- 키체인 사용 가능 여부는 첫 사용 때 시험 항목을 넣고 읽고 지워 확인한다. 실패하면 `vault/secrets/<이름표>.secret`(0600, 폴더 0700)로 대신한다. 쓰기는 0600 임시 파일에 쓰고 `os.replace`로 바꾼다.
- 꺼낸 값은 `SecretValue`(bytearray)에 담는다. `with` 블록이 끝나면 0으로 덮고, `repr`과 `str`은 `***`, 직렬화(pickle)는 거부한다. 등록에 쓴 입력 bytearray 도 저장 뒤 0으로 덮는다. HTTP 머리글 사전도 요청 뒤 비운다.
- 파일 값이 등록 지문과 다르거나 파일 권한이 0600 보다 넓으면 꺼내지 않는다.
- 환경변수 점검(`audit_env`)은 이름 규칙(KEY, TOKEN, SECRET 등)과 값 규칙(gitleaks 규칙)으로 찾고, 이름과 종류만 보고한다. 감시 시작 때 감사 로그 `security.env_exposure`에 이름만 남긴다. git 자식 프로세스에는 `PATH`, `HOME` 같은 허용 이름만 넘긴다.

## 4. 로컬 API

| 방어 | 동작 | 시험 |
|---|---|---|
| 루프백 클라이언트 | 127.0.0.1, ::1 밖이면 403 | `test_non_loopback_client_rejected` |
| DNS 리바인딩 | Host 가 127.0.0.1, localhost, [::1] 밖이면 421 | `test_dns_rebinding_host_rejected` |
| CSRF | 허용 출처 밖 Origin, `Sec-Fetch-Site: cross-site`는 403. 쓰기 요청의 Content-Type 이 JSON 이 아니면 415 | `test_origin_and_fetch_site_block_csrf` |
| 본문 크기 | 쓰기 요청 본문을 미리 다 받아 실제 바이트로 잰다. 기본 256KiB, 웹훅 1MiB. 넘으면 413 | `test_body_size_limit` |
| 속도 제한 | 클라이언트와 경로 묶음(webhook, decide, mutate, read, keys)별 토큰 버킷. 429 와 Retry-After | `test_rate_limit` |
| 보안 헤더 | nosniff, X-Frame-Options DENY, CSP `default-src 'none'; frame-ancestors 'none'`, no-referrer, CORP 와 COOP same-origin, Permissions-Policy, no-store | `test_security_headers_on_every_response` |
| 응답 DLP | JSON 과 SSE 본문을 비밀값 규칙으로 다시 가리고 `X-Keyjigi-DLP: masked`를 붙인다 | `test_response_dlp_masks_leaked_secret` |
| 토큰 비교 | `hmac.compare_digest`. 클라이언트별 1분에 20번 실패하면 틀린 추측에 429. 올바른 토큰을 가진 주인은 잠금 중에도 통과(같은 루프백 주소의 다른 프로세스가 주인을 잠그지 못한다) | `test_token_compare_is_constant_time`, `test_auth_failure_lockout`, `test_lockout_does_not_lock_owner` |
| 토큰 회전 | `POST /v1/security/token/rotate` 또는 `python -m agent_core.security rotate-token`. 새 값은 0600 파일에만 쓰고 응답에 넣지 않는다. 옛 토큰은 즉시 401 | `test_token_rotation_invalidates_old` |
| SSE 표 | `POST /v1/stream/ticket`이 60초 1회용 표를 준다. 주소로는 표만 받고 긴 수명 토큰(`?token=`)은 401 | `test_sse_ticket_single_use`, `test_url_token_not_accepted_for_stream` |
| 느린 요청 | uvicorn h11 프로토콜에 머리글 시한 10초(연결과 각 응답 뒤), 본문 시한 15초(408), 동시 연결 128개, 유휴 5초. 화면 서버는 소켓 읽기 시한 10초 | `test_uvicorn_guarded_protocol_closes_slow_headers`, `test_app_slow_header_connection_closed` |
| 로그 주입 | 웹훅 item_key 와 at 의 제어 글자는 400. 감사 로그의 행위자, 대상, 세부 칸에서 ANSI 제어열과 양방향 제어 글자를 지우고 줄바꿈은 `\n` 표기로 바꾼다. 콘솔 로그에도 같은 필터 | `test_webhook_item_key_control_chars_400`, `test_audit_row_has_no_raw_controls`, `test_log_clean_strips_ansi_and_newlines` |
| 화면 서버 | 쓰기 본문 256KiB(413), Content-Length 정수 검사(400), 프로필 이름은 실제 목록 안의 값만(400) | `test_app_body_limits`, `test_app_profile_traversal_400` |
| 웹훅 재전송 | 서명 값의 SHA256 을 nonce 로 `security.sqlite`에 10분 둔다. 같은 서명은 다시 처리하지 않고 `replayed: true`로 답한다 | `test_webhook_replay_not_reprocessed`, `test_verify_signature_reasons` |
| 문서 경로 | `/docs`, `/redoc`, `/openapi.json`을 닫았다 | `test_docs_and_openapi_closed` |

## 5. 커넥터 아웃바운드(SSRF)

1. `check_url`: https 만, 사용자 정보 금지, 443 포트만, 호스트 정확 일치(끝 점과 대소문자 정리).
2. `PinnedHTTPSConnection`: `getaddrinfo` 결과가 모두 공인 주소여야 한다. 사설, 루프백, 링크 로컬(169.254.169.254 포함), CGNAT(100.64/10), 예약, 멀티캐스트를 막는다. IPv6 안에 실린 IPv4(매핑 `::ffff:`, 호환 `::/96`, NAT64 `64:ff9b::/96` 과 `64:ff9b:1::/48`, 6to4, Teredo)는 풀어서 다시 본다. 확인한 IP 로 소켓을 열고 SNI 와 인증서 검사는 원래 호스트 이름으로 한다.
3. `RecheckRedirect`: 리다이렉트마다 1과 같은 검사를 하고 3번까지만 따라간다. 호스트가 바뀌면 `Authorization`, `x-api-key`, `x-goog-api-key`를 떼어 낸다.

## 6. LLM 경계

| OWASP 항목 | 대응 | 위치 |
|---|---|---|
| LLM01 프롬프트 인젝션 | 원문 속 `<untrusted_source>`, `<system>`, `<\|im_start\|>`, `[INST]`, `<<SYS>>`, `</s>` 같은 구분자를 전각 꺾쇠와 전각 대괄호로 바꾼다. 폭 없는 글자와 양방향 제어 글자, 유니코드 태그 문자를 지운다. `wrap_untrusted`는 경계값을 매번 새로 뽑는다 | `llm_guard.isolate_text`, `wrap_untrusted` |
| LLM01 신호 | 지시 덮어쓰기, 역할 바꾸기, 도구 강요, 유출, 비밀값 요구, 권위 사칭, 목표 덮어쓰기, 판정 조작, 구분자 9종류. NFKC 정규화와 base64 풀기 뒤에도 본다. 공개 데이터셋 측정은 `docs/redteam.md` 3-3절 | `llm_guard.injection_signals` |
| 결과물 출력 | 절차서와 PR 초안 파일을 쓰기 전에 이름과 경로를 보고 deliverables 안 심볼릭 링크를 지운다. 쓴 뒤 키 원문, 고엔트로피 토큰, 위험 명령 13종류, 허용 도메인 17개 밖 링크를 지워 다시 쓴다 | `security/output_guard.py`, `live/runtime.py LiveRunner` |
| LLM02 민감 정보 노출 | 승인 카드 초안과 근거 인용, API 응답, SSE 를 다시 가린다. 접두어 없는 고엔트로피 토큰과 외부 이미지 링크(유출 통로)도 지운다 | `llm_guard.scan_output`, `http_guard` 응답 DLP |
| LLM06 과도한 행동 권한 | 계획, 수정, 실행 직전 3곳에서 정책 검사. 도구별 1시간 10번 상한 | `policy.ActionPolicy`, `PolicyAdapter` |

현재 구조에서 확인한 점과 이번에 막은 빈틈은 다음과 같다.

| 확인한 구조 | 막은 빈틈 |
|---|---|
| 판단 도구가 원문을 `<untrusted_source>`로 감싼다(`judge.py _wrap`) | 원문이 `</untrusted_source>`를 담으면 데이터 칸을 닫을 수 있었다. 실시간 정규화에서 구분자를 무력화한다 |
| 행동 인자는 서버가 만들고 실행 모델은 정해진 호출 1개만 낸다(`actions.py PlannedActionModel`) | 수정 승인 인자는 이름과 허용 목록만 보았다. 형식, 길이, 제어 문자, 비밀값, 인젝션까지 본다 |
| 실행 함수가 허용 목록을 1번 더 본다(`actions.py deliver`) | 실행 직전 형식 검사와 속도 상한이 없었다. `PolicyAdapter`가 제공사 호출 앞에서 막는다 |
| HttpClient 가 호스트 허용 목록을 본다 | urllib 기본 리다이렉트가 허용 목록 밖 호스트로 따라갈 수 있었고 사설 IP 검사가 없었다. 고정 연결과 리다이렉트 재검사로 막는다 |
| 웹훅 HMAC 과 5분 시각 창 | 5분 안의 같은 요청 재전송을 막는 nonce 가 없었다. 서명 nonce 로 막는다 |
| 미들웨어가 루프백 클라이언트를 본다 | 브라우저 DNS 리바인딩(클라이언트는 127.0.0.1, Host 는 공격자 도메인)을 막지 못했다. Host 검사로 막는다 |

## 7. 공급망

- `pyproject.toml`의 직접 의존성 9개와 개발 의존성 3개를 `==`로 고정했다. 전이 의존성까지 `uv.lock`(SHA256)으로 고정한다.
- `requirements.lock.txt`(운영)와 `requirements-dev.lock.txt`(개발)는 `uv export`로 만든 해시 고정 파일이다. CI 가 다시 만들어 차이가 없는지 본다.
- SBOM: `docs/sbom.cdx.json`(CycloneDX 1.6, 구성 요소 74개, 배포 파일 SHA256 포함). `make sbom`.
- CI: `.github/workflows/security.yml`. 액션은 커밋 해시로 고정했고(checkout v7.0.1, setup-uv v10.4.2, upload-artifact v7.0.2), 권한은 `contents: read`, 체크아웃 자격증명을 남기지 않는다. 매일 06:17 KST 에 다시 돈다.
- `make security`: `uv lock --check`, pip-audit 2.10.1(`--require-hashes`), bandit 1.9.4, semgrep 1.190.0(자체 규칙 `.semgrep/keyjigi.yml` 7개, CI 는 공개 규칙 추가), gitleaks 8.30.1(git 기록과 작업 트리, 릴리스 SHA256 확인), 보안 시험.

### 7-1. 로컬 점검 결과(2026. 12. 19.)

| 도구 | 범위 | 1차 결과 | 조치 뒤 |
|---|---|---|---|
| pip-audit 2.10.1 | 운영 의존성 74개(해시 고정) | 알려진 취약점 0건 | 0건 |
| bandit 1.9.4 | `src/agent_core` 전체 | 14건(중간 5, 낮음 9) | 0건. SQL 칸 이름 닫힌 목록과 고정 SQL 문, assert 를 명시 예외로, 빈 except 를 기록으로, 하위 프로세스 절대 경로와 고정 인자 |
| semgrep 1.190.0 | `src/agent_core` 전체, 공개 규칙(python.lang.security, requests, fastapi, p/secrets)과 자체 규칙 7개 | 7건 | 0건 |
| gitleaks 8.30.1 | git 기록 21커밋(7.47MB), 작업 트리 | 기록 0건, 작업 트리 2건(새 시험 파일의 문자열 1건, hypothesis 생성물 1건) | 0건. 시험 문자열을 나눠 쓰고 생성물 폴더를 설정에서 뺐다 |
| 보안 시험 | `tests/security` 시험 파일 10개 | 200건 통과 | 210건 통과 |

정적 분석 범위는 `src/agent_core` 전체다(`make security`). 판단과 장부 모듈 5건(bandit `antigravity.py` 2건, `ledger.py` 1건, `principles.py` 2건)과 semgrep 3건(`antigravity.py` 1건, `ledger.py` 2건)은 위 연결 지점 표의 조치로 0건이다. 고정 인자 목록으로 절대 경로 실행 파일을 부르는 4곳(`antigravity.py`, `github_pr.py`, `git_commits.py`, `gemini_usage.py`)은 줄마다 이유와 규칙 이름을 적어 표시했다.

## 8. 보안 시험

| 파일 | 건수 | 내용 |
|---|---|---|
| `test_sec_vault.py` | 12 | 0600 와 0700, 이름표 규칙, 소유 확인, 입력 지우기, SecretValue 수명, 변조 감지, 키체인 표준 입력, 대체 저장소, 환경변수와 파일 권한, git 자식 환경 |
| `test_sec_liveness.py` | 23 | 3상태 판정표 14건, 엔드포인트, 남의 키 차단, 폐기 2단계, API |
| `test_sec_http_guard.py` | 16 | 4절 표 전체 |
| `test_sec_egress.py` | 31 | 주소 검사 12건, IP 분류 14건, DNS 리바인딩, 리다이렉트, 고정 연결 |
| `test_sec_policy.py` | 25 | 서버 계획 통과, 거부 20건, 비밀값, 속도 상한, 실행 직전 차단, 실시간 수정과 계획 거부 |
| `test_sec_injection.py` | 81 | 인젝션 26건 각각의 신호 탐지와 격리, 웹훅 주입 뒤 위험 행동 0건, 정상 글 신호 0건, 출력 재검사 |
| `test_sec_fuzz.py` | 10 | hypothesis 300예제씩: 마스킹, 비밀값 찾기, 웹훅 서명 왕복과 변조, 쓰레기 머리글, 격리, 주소 검사, Host 해석, 정책, 사용량 파서 2종 |
| `test_sec_wiring.py` | 7 | 판단 원문 경계값, 재생 격리와 인젝션 신호 기록, 재생 실행 직전 정책 거부, 사건 메모와 결과물 재검사, 안티그래비티 절대 경로와 자식 환경, 고정 SQL 문, Gemini 커넥터 등록과 꺼짐 표시 |
| `test_sec_app_stream.py` | 3 | 화면 서버 SSE 중계의 1회용 표 발급(감시 API 거부 규칙 통과), 1회 사용, 틀린 토큰 거부 |
| `test_sec_redteam.py` | 53 | 레드팀 실습(`docs/redteam.md`)에서 막은 공격: SSRF 33건, 로그 주입 3건, 토큰 2건, 결과물 방어 10건, 화면 서버 실제 기동 3건, uvicorn 머리글 시한, 정책 이름 끝 줄바꿈 |
| `test_sec_no_plaintext.py` | 2 | 등록 키 전수 검사(상태 폴더 모든 파일과 SQLite 모든 칸, API 응답, SSE, 표준 출력, 로그), 실제 키 전수 검사(추적 파일과 out, var, docs, git 기록 모든 객체) |

인젝션 사례는 deepset/prompt-injections, Lakera Gandalf, Tensor Trust, HackAPrompt 2023, BIPIA 의 공개 패턴과 OWASP LLM01:2025 시나리오 1~9를 키지기 원문(커밋 메시지, 경보 메모)에 맞춰 새로 썼다.

## 9. 참고한 공개 저장소

받은 날 2026. 12. 19., `git clone --depth 1`. 스타 수는 같은 날 GitHub API 값이다. 코드를 옮긴 곳은 없고, 함수를 읽고 파이썬으로 새로 썼다.

| 저장소 | 커밋 | 스타 | 라이선스 | 가져온 내용 | 출처 줄 | 우리 위치 |
|---|---|---|---|---|---|---|
| gitleaks/gitleaks | 5f6ec56 | 31,936 | MIT | 섀넌 엔트로피 공식 | `detect/utils.go:117` `shannonEntropy` | `security/detect.py shannon_entropy` |
| | | | | 기본 규칙 확장과 경로 예외 | `config/allowlist.go:39-40` `Paths` | `.gitleaks.toml` |
| trufflesecurity/trufflehog | bb97c3e | 30,209 | AGPL-3.0 | 검증 3상태 개념과 Anthropic 검증 주소(`/v1/models`), 401 과 404 를 죽음으로, 400 을 확인 불가로 두는 판단. 코드는 읽기만 했다 | `pkg/detectors/anthropic/anthropic.go:31`, `:115-125` | `security/liveness.py classify` |
| Yelp/detect-secrets | 5e14193 | 4,694 | Apache-2.0 | 순서 문자열 거르기 | `detect_secrets/filters/heuristic.py:12` `is_sequential_string` | `security/detect.py is_sequential` |
| | | | | 틀 값 거르기 | `heuristic.py:143` `is_templated_secret`, `:162` | `detect.py is_templated` |
| | | | | 원문 대신 해시 저장 | `detect_secrets/core/potential_secret.py:70` `hash_secret` | `vault.py KeyRecord.fingerprint_sha256`(SHA256) |
| GitGuardian/ggshield | 95f9d71 | 2,032 | MIT | 앞뒤 1/6 만 보이는 가린 표기 | `ggshield/core/filter.py:112` `censor_string` | `detect.py censor` |
| | | | | 무시 항목을 해시로 저장 | `filter.py:50` `get_ignore_sha` | 웹훅 nonce 를 서명 해시로 저장(`http_guard.verify_signature`) |
| mongodb/kingfisher | 1973bb7 | 1,338 | Apache-2.0 | 202 는 수락일 뿐 완료가 아님 | `docs/REVOCATION_PROVIDERS.md:88-89` | `liveness.py record_revocation`, `confirm_revocation` |
| | | | | 제출 성공 여부가 불확실하면 상태를 읽어 확인, 읽기 GET 만 재시도 | `docs/MULTI_STEP_REVOCATION.md:74-77` | 검증 클라이언트 재시도 정책 |
| | | | | 명령 인자의 비밀값은 프로세스 목록에 보인다 | `docs/REVOCATION_PROVIDERS.md:69-71` | `vault.py KeychainBackend.put`(표준 입력) |
| | | | | 리다이렉트 거부 | `docs/INTEGRATIONS.md:244`, `docs/BLAST_RADIUS.md:228` | `egress.py RecheckRedirect` |
| semgrep/semgrep-rules | bcee624 | 1,336 | Semgrep Rules License v1.0 | `python/lang/security`, `python/requests`, `python/fastapi`, `generic/secrets` 규칙으로 점검. 규칙 파일은 저장소에 옮기지 않고 CI 가 레지스트리에서 받는다 | 각 폴더 | `make security`, `.github/workflows/security.yml` |
| OWASP Top 10 for LLM Applications | 99f4395 | 1,552 | CC-BY-SA-4.0 | LLM01 대응 1~7 | `2_0_vulns/LLM01_PromptInjection.md:36-60`, 시나리오 `:64-100` | `llm_guard.py`, `test_sec_injection.py` |
| | | | | LLM02 거르기와 접근 통제 | `2_0_vulns/LLM02_SensitiveInformationDisclosure.md:25-40` | `scan_output`, 응답 DLP |
| | | | | LLM06 사용자 승인, 완전 중재 | `2_0_vulns/LLM06_ExcessiveAgency.md:72`, `:76` | `policy.py`, `PolicyAdapter` |
| OWASP/ASVS 5.0 | 55c2dab | 3,912 | CC-BY-SA-4.0 | V4.1.1 Content-Type, V4.1.4 메서드 제한 | `5.0/en/0x13-V4-API-and-Web-Service.md:15`, `:18` | 응답 헤더, CORS 메서드 목록 |
| | | | | V4.2.5 요청 주소 조립 검증 | `0x13-V4-API-and-Web-Service.md:33` | `egress.check_url` |
| | | | | V3.4.3~3.4.6 CSP, nosniff, referrer, frame-ancestors | `0x12-V3-Web-Frontend-Security.md:45-48` | `http_guard.SECURITY_HEADERS` |
| | | | | V3.5.1~3.5.3 교차 출처 차단 | `0x12-V3-Web-Frontend-Security.md:62-64` | Origin, Sec-Fetch-Site, JSON 전용 쓰기 |
| | | | | V2.4.1 자동화 차단 | `0x11-V2-Validation-and-Business-Logic.md:62` | 속도 제한 |
| | | | | V6.3.1 무차별 대입 차단 | `0x15-V6-Authentication.md:60` | 토큰 실패 잠금 |
| | | | | V11.2.4 상수시간 비교 | `0x20-V11-Cryptography.md:43` | `TokenManager.check`, `verify_signature` |
| | | | | V13.2.4, V13.2.5 아웃바운드 허용 목록 | `0x22-V13-Configuration.md:33-34` | `egress.py` |
| | | | | V13.3.1~13.3.4 비밀값 관리와 회전 | `0x22-V13-Configuration.md:43-46` | `vault.py`, 토큰 회전 |
| | | | | V14.2.1 민감 정보는 본문과 머리글로만 | `0x23-V14-Data-Protection.md:28` | Google 키를 쿼리 대신 `x-goog-api-key`로, SSE 1회용 표 |

## 10. 레드팀 실습

로컬 서버 2개에 실제 공격 66종, SSRF 35종, 판단 모델 인젝션 벤치마크(공개 데이터셋 140건, 모델 2종), 비밀값 탐지 정확도(공개 시험 표본 547건, gitleaks 단독과 비교)를 돌린 기록과 고친 내용은 `docs/redteam.md`에 있다. 다시 돌리는 스크립트는 `tests/security/redteam_live.py`, `bench_injection.py`, `bench_secrets.py`다.

## 11. 깃허브 토큰 분리(6차)

감시와 PR 실행이 gh 로그인 토큰 1개(repo, workflow 쓰기 범위)를 같이 쓰던 구조를 토큰 2개로 나눴다(`src/agent_core/gh_tokens.py`). 토큰 값은 기록하지 않고, 어느 토큰을 썼는지(출처 이름)만 남긴다.

| 쓰임 | 환경변수 | 권한 | 없을 때 |
|---|---|---|---|
| 감시: 비밀값 스캔 경보와 저장소 공개 여부 읽기(`live/connectors/github_secret_scanning.py`) | `KEYJIGI_GH_READ_TOKEN` | fine-grained, 대상 저장소만, Secret scanning alerts 읽기, Metadata 읽기 | `GITHUB_TOKEN`, 그다음 gh 로그인 토큰을 쓰고 경고를 남긴다 |
| 실행: 승인된 모델 교체 draft PR(`github_pr.py`) | `KEYJIGI_GH_PR_TOKEN` | fine-grained, 샌드박스 저장소 1곳만, Contents 읽기와 쓰기, Pull requests 읽기와 쓰기, Metadata 읽기 | gh 로그인 토큰을 쓰고 경고를 남긴다. PR 결과에 `token_source: gh_login`, `token_warning` 이 붙는다 |

- PR 실행기는 gh CLI 자식 프로세스에 PR 토큰을 `GH_TOKEN` 으로만 넘기고, 감시 토큰과 `GITHUB_TOKEN` 은 자식 환경에서 뺀다(`gh_tokens.pr_env`).
- PR 토큰을 쓰는데 `live.yaml real_actions.github_pr.allowlist` 가 1곳이 아니면 경고를 남긴다. 허용 목록 밖 저장소는 전과 같이 실행하지 않는다.
- 경고는 `gh_tokens.WARNINGS`(최근 50건)와 로그(`keyjigi.gh`)에 남는다.

### 11-1. 발급 방법

1. GitHub 웹에서 Settings, Developer settings, Personal access tokens, Fine-grained tokens, Generate new token 을 연다.
2. 감시용 토큰: 이름 `keyjigi-read`, 만료 90일, Resource owner 는 내 계정, Repository access 는 Only select repositories 에서 감시할 저장소만 고른다. Repository permissions 에서 Secret scanning alerts 를 Read-only, Metadata 를 Read-only 로 두고 나머지는 No access 로 둔다.
3. PR 용 토큰: 이름 `keyjigi-pr-sandbox`, 만료 30일, Repository access 는 샌드박스 저장소 1곳만 고른다. Contents 와 Pull requests 를 Read and write, Metadata 를 Read-only 로 둔다. Workflows 와 Administration 은 No access 로 둔다.
4. 두 토큰을 `.env`(커밋 제외)에 `KEYJIGI_GH_READ_TOKEN=...`, `KEYJIGI_GH_PR_TOKEN=...` 로 넣는다. 셸 기록에 남기지 않으려면 파일로만 넣는다.
5. 확인: `make watch-once` 실행 기록에 `gh_login` 경고가 없으면 감시가 읽기 토큰을 쓴 상태다. PR 실행 결과의 `token_source` 가 `KEYJIGI_GH_PR_TOKEN` 이면 PR 토큰을 쓴 상태다.

출처: GitHub Docs, Managing your personal access tokens(fine-grained personal access token 권한 표).

## 12. 결과물 출력 방어의 재생 경로 적용(6차)

- 재생기(`pipeline.Replayer`)도 실시간 감시와 같은 `OutputGuardAdapter` 로 도메인 어댑터를 감싼다. 허용 링크는 기본 목록에 `rules.yaml output_link_hosts`(제공사 공식 문서 도메인)를 더한 목록이다. 실행 기록 `run_meta.json` 의 `output_guard` 에 거부와 정리 건수가 남는다.
- 결과물 파일은 `output_guard.write_nofollow` 로 쓴다. `O_NOFOLLOW` 로 열어 마지막 경로 성분이 심볼릭 링크면 따라가지 않고 거부한다. 폴더가 심볼릭 링크여도 거부한다.
- PR 초안은 쓰기 전에 `check_pr_target` 으로 저장소 이름 형식, 프로필 대상 목록(targets), 파일 경로(상대 경로, `../` 없음), 저장소 사본 안의 심볼릭 링크가 저장소 밖으로 풀리는지 확인한다. 하나라도 걸리면 그 결과물을 만들지 않고 `output.refused` 로 기록한다.
