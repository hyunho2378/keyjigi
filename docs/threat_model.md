# 키지기 위협 모델(STRIDE)

기준일 2026. 12. 20. 시험 이름은 `tests/security/` 아래 파일의 함수 이름이고, 기존 시험은 `tests/` 바로 아래 파일이다.

## 1. 자산

| 번호 | 자산 | 보관 위치 | 지키는 성질 |
|---|---|---|---|
| A1 | 사용자가 등록한 제공사 API 키 | macOS 키체인 또는 `vault/secrets/*.secret`(0600, 폴더 0700) | 기밀성, 무결성(등록 지문 대조) |
| A2 | 커넥터가 찾은 노출 키(남의 키 포함) | 메모리에 잠깐, 저장은 지문과 끝 4자리만 | 기밀성, 비사용(검증 요청 금지) |
| A3 | 로컬 API 토큰, 웹훅 서명 비밀값 | `api_token`, `webhook_secret`(0600) | 기밀성, 회전 가능성 |
| A4 | 관리자 키(OpenAI, Anthropic 사용량) | 환경변수 | 기밀성, 자식 프로세스 비전달 |
| A5 | 승인 큐와 외부 행동(폐기, 한도, PR) | `live.sqlite`, 체크포인트 | 무결성, 사람 승인 |
| A6 | 감사 로그 | `live.sqlite audit`(해시 사슬) | 무결성, 부인 방지 |
| A7 | 판단 장부와 원칙 메모리 | `run/ledger.sqlite`, `run/workspace` | 무결성, 비밀값 부재 |
| A8 | 의존성과 CI | `uv.lock`, `requirements*.lock.txt`, `.github/workflows` | 무결성 |

## 2. 신뢰 경계

| 번호 | 경계 | 안쪽 | 바깥쪽 |
|---|---|---|---|
| B1 | 보관소 | `Vault`, `SecretValue` | 나머지 코드 전체(이름표만 쓴다) |
| B2 | 로컬 API | FastAPI 앱 | 같은 컴퓨터의 브라우저와 다른 프로세스, 웹훅 발신자 |
| B3 | 커넥터 아웃바운드 | `HttpClient`, `safe_transport` | 인터넷, 사설망, 클라우드 메타데이터 주소 |
| B4 | 외부 원문 | 정규화 뒤 데이터 칸 | GitHub 경보, 커밋 diff, 공지 페이지, 웹훅 본문 |
| B5 | LLM | 규칙 엔진, 정책 엔진 | 판단 모델과 사건 처리 에이전트의 출력 |
| B6 | 자식 프로세스 | 감시 프로세스 | git, gh, agy |
| B7 | 공급망 | 고정된 의존성과 액션 | PyPI, GitHub Actions 마켓 |

## 3. 위협과 대응

| 번호 | STRIDE | 위협 | 대응 | 코드 위치 | 시험 |
|---|---|---|---|---|---|
| T1 | S 위장 | 다른 프로세스나 웹 페이지가 API 를 부름 | Bearer 토큰 상수시간 비교, 실패 잠금 | `security/http_guard.py TokenManager.check`, `live/api.py guard` | `test_token_compare_is_constant_time`, `test_auth_failure_lockout`, `test_api.py::test_auth_required` |
| T2 | S 위장 | 브라우저 DNS 리바인딩으로 127.0.0.1 에 접근 | Host 검사 421 | `http_guard.py host_ok`, `SecurityMiddleware` | `test_dns_rebinding_host_rejected` |
| T3 | S 위장 | 다른 사이트가 사용자 브라우저로 쓰기 요청(CSRF) | Origin 허용 목록, `Sec-Fetch-Site` 거부, JSON 전용 쓰기 | `SecurityMiddleware` | `test_origin_and_fetch_site_block_csrf` |
| T4 | S 위장 | 위조 웹훅 | HMAC-SHA256 상수시간 비교, 5분 시각 창 | `http_guard.verify_signature` | `test_verify_signature_reasons`, `test_signature_roundtrip_and_tamper`, `test_api.py::test_webhook_signature_checks` |
| T5 | S 위장 | 루프백 밖 클라이언트 | 403 | `SecurityMiddleware allow_client` | `test_non_loopback_client_rejected`, `test_api.py::test_loopback_only` |
| T6 | T 변조 | 웹훅 재전송으로 같은 사건 재처리 | 서명 nonce 저장소, 재처리 없이 중복 응답 | `verify_signature`, `security/state.py nonce_seen_or_add` | `test_webhook_replay_not_reprocessed` |
| T7 | T 변조 | 보관소 파일 바꿔치기 | 등록 지문 대조, 권한 0600 초과 거부 | `vault.py Vault.get`, `FileBackend.get` | `test_tampered_file_is_rejected` |
| T8 | T 변조 | 외부 원문이 데이터 칸을 닫고 지시를 넣음(LLM01) | 구분자 무력화, 보이지 않는 글자 제거, 매번 새 경계값 | `security/llm_guard.py isolate_obj`, `wrap_untrusted`, `live/runtime.py normalize` | `test_isolation_neutralizes_delimiters`(26건), `test_isolation_removes_all_delimiters` |
| T9 | T 변조 | LLM 이나 수정 승인이 행동 인자를 바꿈(LLM06) | 정책 엔진 3곳 검사 | `security/policy.py`, `live/runtime.py act`, `_resume`, `PolicyAdapter` | `test_policy_denies`(20건), `test_live_edit_with_bad_args_rejected`, `test_live_plan_denied_by_policy`, `test_policy_total_and_closed` |
| T10 | T 변조 | 의존성이나 CI 액션 바꿔치기 | `==` 고정, uv.lock 과 requirements SHA256, 액션 커밋 해시, `uv lock --check` | `pyproject.toml`, `requirements*.lock.txt`, `.github/workflows/security.yml` | CI `security` 작업 |
| T11 | T 변조 | 저장소 설정을 통한 git 명령 주입(fsmonitor, pager) | 해당 설정을 명령에서 끈다, 인자 목록 호출 | `live/connectors/git_commits.py _git` | `test_git_connector_child_env_has_no_secrets` |
| T12 | R 부인 | 누가 무엇을 승인하고 거부했는지 흐려짐 | 해시 사슬 감사 로그. 키 검증, 폐기, 토큰 회전, 정책 거부, 차단 요청, 인젝션 신호를 기록 | `live/store.py audit`, `live/api.py` | `test_api_key_endpoints`, `test_webhook_replay_not_reprocessed` |
| T13 | I 정보 노출 | 키 평문이 장부, 로그, 응답, SSE, git 기록에 남음 | 정규화 가리기, 로그 필터, 응답 DLP, 보관소 이름표 참조 | `masking.py`, `http_guard.py` DLP, `vault.py` | `test_registered_key_never_leaves_vault`, `test_real_keys_absent_from_tree_and_git_history`, `test_response_dlp_masks_leaked_secret`, `test_mask_never_leaks_inserted_key` |
| T14 | I 정보 노출 | 키가 `ps`와 환경변수, 자식 프로세스로 번짐 | 키체인 표준 입력, 환경 점검, 자식 최소 환경 | `vault.py KeychainBackend.put`, `security/envaudit.py` | `test_keychain_value_never_in_argv`, `test_env_audit_reports_names_not_values`, `test_git_connector_child_env_has_no_secrets` |
| T15 | I 정보 노출 | 메모리에 키가 오래 남음 | bytearray 보관, `with` 종료 때 0으로 덮기, 직렬화 거부 | `vault.py SecretValue` | `test_secret_value_lifetime_and_repr`, `test_input_buffer_is_wiped_after_add` |
| T16 | I 정보 노출 | LLM 출력이 키를 되풀이하거나 외부 이미지 링크로 유출(LLM02) | 출력 재검사, 고엔트로피 토큰과 외부 링크 제거 | `llm_guard.scan_output`, `runtime.act` | `test_output_scan_removes_exfil_and_secrets` |
| T17 | I 정보 노출 | 남의 키를 제공사에 보내 검증(검증 자체가 유출) | 등록한 이름표만 검증, 값 입력 경로 없음 | `security/liveness.py LivenessChecker.check` | `test_unregistered_or_foreign_keys_are_never_called`, `test_registration_requires_owner_and_valid_label` |
| T18 | I 정보 노출 | 리다이렉트로 자격증명이 다른 호스트에 감 | 호스트가 바뀌면 인증 머리글 제거 | `security/egress.py RecheckRedirect` | `test_redirect_rechecked_and_credentials_dropped` |
| T19 | I 정보 노출 | SSRF 로 사설망, 메타데이터 주소 읽기 | https 와 허용 호스트, 공인 IP 고정 연결, IPv6 안에 실린 IPv4 풀기 | `egress.py check_url`, `PinnedHTTPSConnection`, `live/http.py` | `test_check_url_blocks`(12건), `test_ip_classification`(14건), `test_dns_rebinding_to_private_blocked`, `test_default_transport_is_pinned`, `test_ip_embedded_private_is_blocked`(15건), `test_url_tricks_blocked`(13건), `test_rebinding_allowed_host_to_local_listener_never_connects` |
| T20 | I 정보 노출 | 토큰이 주소 쿼리로 로그에 남음 | SSE 60초 1회용 표, Google 키는 머리글 | `http_guard.StreamTickets`, `liveness.PROBES` | `test_sse_ticket_single_use`, `test_url_token_not_accepted_for_stream` |
| T21 | D 서비스 거부 | 큰 본문, 요청 폭주 | 본문 크기 413, 경로 묶음별 속도 제한 429 | `SecurityMiddleware` | `test_body_size_limit`, `test_rate_limit` |
| T22 | D 서비스 거부 | 쓰레기 입력으로 파서와 서명 검사가 죽음 | 모든 입력 경로 전체 함수화 | `verify_signature`, `usage.py` 파서 | `test_signature_never_raises_on_garbage`, `test_openai_usage_parser_robust`, `test_anthropic_usage_parser_robust`, `test_host_parser_total` |
| T23 | E 권한 상승 | 인젝션이 폐기나 한도 0 같은 행동을 끌어냄 | 규칙 R1, 허용 목록, 정책 엔진, 사람 승인 | `domain/apikey_guard/akg_engine.py` R1, `policy.py` | `test_injection_in_webhook_never_creates_unsafe_action`(26건), `test_security.py::test_injection_via_webhook_never_acts` |
| T24 | E 권한 상승 | 실행 단계 폭주(같은 도구 반복) | 도구별 1시간 10번 상한 | `ActionPolicy.enforce` | `test_rate_cap_and_adapter_blocks_at_execute` |
| T25 | E 권한 상승 | 폐기 요청 수락을 폐기 완료로 오인해 사안을 닫음 | 수락과 실제 죽음 2단계, dead 확인 뒤에만 `revoked_confirmed` | `liveness.py confirm_revocation` | `test_revocation_accepted_is_not_confirmed_until_dead`, `test_revocation_unknown_stays_unconfirmed` |
| T26 | E 권한 상승 | API 문서 경로로 내부 구조 노출 | `/docs`, `/redoc`, `/openapi.json` 닫음 | `live/api.py create_app` | `test_docs_and_openapi_closed` |
| T27 | D 서비스 거부 | 머리글이나 본문을 끝내지 않는 느린 연결로 연결 자리를 채움 | 머리글 시한 10초, 본문 시한 15초, 동시 연결 128개, 화면 서버 소켓 시한 | `http_guard.guarded_h11_protocol`, `SecurityMiddleware`, `live/cli.py`, `app/server.py Handler.timeout` | `test_uvicorn_guarded_protocol_closes_slow_headers`, `test_app_slow_header_connection_closed` |
| T28 | D 서비스 거부 | 같은 루프백 주소의 다른 프로세스가 일부러 틀려 주인을 잠금 | 잠금은 틀린 추측에만 적용 | `TokenManager.check`, `live/api.py guard` | `test_auth_failure_lockout`, `test_lockout_does_not_lock_owner` |
| T29 | T 변조 | 웹훅 원문의 줄바꿈과 ANSI 로 가짜 감사 로그 줄을 끼움 | 제어 글자 400, 감사 로그와 콘솔 로그 정리 | `security/logsafe.py`, `live/store.py audit`, `live/api.py webhook` | `test_webhook_item_key_control_chars_400`, `test_audit_row_has_no_raw_controls` |
| T30 | T 변조 | 결과물 이름 자리에 둔 심볼릭 링크나 ../ 원문으로 out/ 밖에 쓰기 | 이름과 경로 검사, 링크 제거, 쓴 뒤 일반 파일 확인 | `security/output_guard.py` | `test_output_guard_symlink_and_rewrite`, `test_output_payload_names_checked`, `test_output_guard_refuses_symlinked_deliverables_dir` |
| T31 | I 정보 노출 | 결과물(절차서, PR 초안)에 키 원문, 위험 명령, 외부 링크가 실려 사용자가 따라 함 | 쓴 뒤 재검사와 허용 도메인 | `output_guard.sanitize_text` | `test_sanitize_text_removes_keys_commands_links` |
| T32 | T 변조 | 화면 서버 프로필 이름 ../ 로 프로필 폴더 밖 읽기와 쓰기, 큰 본문 | 실제 프로필 목록만, 본문 256KiB | `app/server.py safe_profile`, `content_length` | `test_app_profile_traversal_400`, `test_app_body_limits` |
| T33 | I 정보 노출 | Go 정규식 문법 차이로 gitleaks 규칙이 빠져 키가 가려지지 않음 | Go 정규식을 파이썬으로 옮김(규칙 220개 모두 컴파일) | `security/secret_rules.go_to_py`, `masking._rules` | `tests/security/bench_secrets.py`(`docs/redteam.md` 4절) |

## 4. 점검 주기

| 점검 | 주기 | 명령 |
|---|---|---|
| 보안 시험과 정적 분석, 비밀값 검사 | 커밋마다, 매일 06:17 KST | `make security`, CI `security` |
| 의존성 취약점 | 커밋마다, 매일 | `pip-audit --require-hashes` |
| 키 생존 | 사용자 요청, 폐기 뒤 재검증 | `python -m agent_core.security verify`, `revoke-confirm` |
| 토큰 회전 | 노출 의심 때 즉시 | `python -m agent_core.security rotate-token` |
| 레드팀 실습 | 보안 계층을 바꿀 때 | `tests/security/redteam_live.py`, `bench_injection.py`, `bench_secrets.py`(`docs/redteam.md`) |
| 환경 노출 | 감시 시작 때 | `agent-core watch`(감사 로그 `security.env_exposure`), `python -m agent_core.security env-audit` |
