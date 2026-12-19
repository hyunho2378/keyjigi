# 키지기 화면(app)

agent-core 재생기를 브라우저에서 돌려 보는 로컬 앱이다. 서버는 `server.py` 1개(표준 라이브러리 http.server)이고 agent_core를 그대로 불러 쓴다. 화면은 React 18과 Vite, 일반 CSS(`web/src/styles.css`, 토큰 `web/src/tokens.js`), lucide-react다. 디자인 기준은 KnotPad이고 규칙은 `UI.md`에 있다.

## 실행

agent-core 폴더에서:

```bash
make setup        # 처음 1번(uv sync)
make -C app app   # http://127.0.0.1:7440 (번호는 7440 하나로 고정. 쓰는 중이면 lsof 안내를 찍고 멈춘다)
```

`web/dist`가 저장소에 들어 있어 Node 없이 뜬다. 화면 코드를 고쳤으면 `make -C app web`(Node 18 이상)으로 다시 빌드한다.

루트 Makefile에 `make app`을 두려면 아래 2줄을 넣는다(루트 Makefile은 도메인 작업과 겹쳐 이 폴더에서 고치지 않았다).

```make
app:
	$(MAKE) -C app app
```

환경변수: `APP_PORT`(기본 7440), `APP_MODE`(기본 offline, 실제 모델은 live), `.env`의 `DOMAIN`.

## 화면

| 주소 | 화면 | 데이터 |
|---|---|---|
| / | 타임라인: 격자 캔버스에 사건을 날짜순으로 놓고 같은 키와 같은 사안을 선으로 잇는다. 재생하면 아이템이 시간순으로 나타난다 | 화면 세션(POST /api/session, /step) |
| /approvals | 승인: 승인을 물은 사건만 밝게 둔 같은 캔버스. 아이템을 누르면 승인, 수정, 거절 모달 | 화면 세션(POST /api/session/decide) |
| /compare | 프로필 비교: 판정이 갈린 사건의 민준과 서연 메모를 나란히 잇는다. 원칙 바꾸기 모달 | approvals.yaml 응답으로 A와 B 재생, POST /api/whatif |
| /outputs | 결과물: 키 교체 절차서, PR 초안과 diff, 비용 원인 보고 | 재생 기록 outputs 파일 |
| /accuracy | 정확도: 사건마다 맞음과 틀림 태그 | agent_core.verify.score |
| /watch | 감시: 원천 6곳의 켜짐과 마지막 HTTP, 다음 폴링, 지금 폴링 단추. 들어온 사건이 SSE로 바로 나타난다 | 실시간 감시 API(/v1/sources, /v1/events, /v1/stream) |
| /approvals 실시간 | 위 막대에서 재생과 실시간을 바꾼다. 실시간은 감시 API 승인 큐에 승인, 수정, 거절을 보낸다 | /v1/approvals(Idempotency-Key) |
| /learning | 학습 화면: 같은 사건의 학습 전과 학습 후 판정을 나란히 잇고, 원칙이 생긴 사건과 그 원칙을 따른 사건을 선으로 잇는다 | GET /api/learning(out/learning 요약과 시나리오 사건) |
| /principles | 원칙: 지금 원칙과 버전 이력, 바꾼 이유와 배운 사건, 되돌리기 | /v1/profile/principles, /v1/profile/history, /v1/profile/rollback |
| /audit | 감사: 해시 사슬 검증 결과와 기록 목록 | /v1/audit |

## 실시간 감시 연결

`make watch`(감시 서버, 127.0.0.1:7441)와 `make app`을 함께 띄운다. 화면은 `/api/live/*`만 부르고, `server.py`가 정해 둔 경로만 `/v1/*`로 넘긴다. 토큰(`var/live/api_token` 또는 `KEYJIGI_API_TOKEN`)은 서버가 읽어 머리글에 붙이며 브라우저로 보내지 않는다. 웹훅 주입(POST /v1/events)은 넘기지 않는다. 감시 서버 주소는 `KEYJIGI_API`, 상태 폴더는 `KEYJIGI_STATE`로 바꾼다.

## 요청 출처 검사

토큰을 붙여 중계하므로 `server.py`는 이 화면이 보낸 요청만 받는다. 아래 조건 중 하나라도 어기면 403이다.

- Host: 127.0.0.1과 localhost만, 포트는 띄운 번호와 같아야 한다
- Origin: 있으면 같은 주소여야 하고, 쓰기 요청(POST)은 반드시 있어야 한다. `Sec-Fetch-Site`가 cross-site나 same-site면 막는다
- 쓰기 요청의 Content-Type은 application/json만 받는다
- 세션 토큰: 화면을 열 때 `kj_csrf` 쿠키(SameSite=Strict)를 새로 발급하고, 쓰기 요청은 같은 값을 `X-Keyjigi-CSRF` 머리글로 다시 보낸다. 서버가 발급한 값이 아니면 막는다

시험: `uv run --no-sync python app/tests/test_origin_guard.py`(빈 포트에 서버를 띄워 다른 출처 POST 9가지 경우를 확인한다).

## 승인이 파이프라인에 들어가는 길

1. 화면 세션은 스레드 1개에서 `Replayer(interactive=True)`를 만들고 사건을 1건씩 `process()`에 넣는다.
2. 행동 판정이면 실행 에이전트가 `interrupt_on`에서 멈춘다. `run_action`이 사람 결정을 받으려고 `actions.ask_terminal`을 부르는데, 서버가 이 함수를 화면 대기 함수로 바꿔 두었다.
3. 화면에서 승인, 수정, 거절을 누르면 그 결정이 `Command(resume=...)`로 그래프에 들어간다. 거절은 코어가 억제 레코드를 저장하고, 다음 같은 사안은 사전 차단에서 침묵(거절한 제안 억제)이 된다.
4. 세션 기록은 `app/.runs/live-<id>/`에 따로 쓴다. `out/`은 건드리지 않는다.

확인(2026. 12. 19., generic 도메인 8건, 프로필 A): 1번 승인 뒤 실행 1건과 재실행 차단, 3번 수정 승인 뒤 고친 본문으로 실행, 6번 거절 뒤 7번이 사전 차단 침묵으로 바뀜.

## 도메인 쪽에서 맞춰 주면 좋은 값

`docs/run_schema.md` 필드를 읽는다. 아래가 있으면 화면에 그대로 쓰고, 없으면 대체값을 쓴다.

- `scene`, `input.summary`: 사건 제목(없으면 payload의 title, subject, body 첫 줄)
- `input.text`: 원문(없으면 어댑터 `render_source`를 redact 뒤에 부른 값)
- `rule.explain`: 판정 아래 설명 문장
- `outputs[]`의 md와 diff 파일: 결과물 화면에 그린다. 비용 보고 md에 시각 열과 금액 열, 평소 열이 있는 표가 있으면 표로 그린다.
- `rules.yaml`의 `reason_labels`(선택): 이유 코드의 화면 이름. 없으면 `web/src/copy.js`의 한국어 이름표
- 프로필 규칙의 `label`(화면 문장)과 `reason` 또는 `source`(그 이유). `profile_name`이나 `user.name`이 있으면 프로필 이름으로 쓴다

## 점검 도구

- `tests/fixture_server.py`: 도메인 결과물이 없을 때 결과물 3종 그리기를 점검하는 서버(포트 7450). 시연과 채점에는 쓰지 않는다.
- 화면 규칙과 색 대비 결과: `UI.md`, 측정 기록 `tests/audit_v8_2026-12-19.json`
- 요청 출처 검사 시험: `tests/test_origin_guard.py`

## 영상 촬영 주소

http://127.0.0.1:7440 에서 찍는다. `make app`은 7440만 쓴다. 다른 프로세스가 쓰고 있으면 다른 번호로 옮기지 않고 멈추므로, 안내대로 그 프로세스를 끄거나 `APP_PORT`로 번호를 정해 띄운다.
