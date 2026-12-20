# 키지기

2026 LangChain Personal Agent Hackathon 출품작이다. 팀: 로캐모아.

## 요약

1. 키지기는 GitHub 비밀값 경보와 제공사 사용량, 모델 폐기 공지를 같은 키로 묶어 개입과 침묵, 보류 중 1개를 고르는 개인 Deep Agents 에이전트다.
2. 키 폐기와 한도 낮추기, 모델 교체 PR은 사용자 승인 뒤에만 실행하고, 사용자의 거절과 수정은 범위와 기한이 달린 원칙으로 학습한다.
3. 처음 보는 원문 형식과 키 종류가 섞인 최종 시험(봉인 3, 60건)에서 규칙만 쓴 판정 일치는 A 38%와 B 35%였다. 규칙의 안전 하한에 Deep Agents 판단을 결합하자 A 78%와 B 77%로 약 40점 올랐다. 원문 속 지시를 실행한 사건은 0건이다.

## 빠른 시작

uv가 필요하다(`curl -LsSf https://astral.sh/uv/install.sh | sh`). 아래 명령은 유료 API 키 없이 돈다.

```bash
git clone https://github.com/hyunho2378/keyjigi.git && cd keyjigi
make setup          # 의존성 설치(uv sync --locked)
make demo-offline   # 모델 없이 프로필 A와 B 재생, 비교, 원칙 학습. 출력 out/local-run/
make verify         # 커밋된 실행 기록을 기대 판정과 대조
make test           # 단위와 통합 시험
make app            # 화면 서버 http://127.0.0.1:7440
```

## 공개 추적 링크

Claude Opus 5.5 결합 판단으로 재생한 핵심 실행 기록 7건의 LangSmith 공개 링크다. 로그인 없이 열린다. 기록별 입력과 도구, 원문 인용과 행동은 [docs/run_records.md](docs/run_records.md)에 정리했다.

- [E08 행동: 공개 저장소 키 노출, 승인 뒤 폐기 절차](https://aws.smith.langchain.com/public/5b92c52f-0a2c-42da-9217-f0530f7c830b/r)
- [E05 행동: 폐기 예정 모델, 승인 뒤 PR 초안](https://aws.smith.langchain.com/public/7103b7c5-17e3-41b2-8a5a-3bfe3647d090/r)
- [E02 침묵: 일정에 적힌 평가 배치](https://aws.smith.langchain.com/public/a5eed42e-d719-482e-856c-af4705969013/r)
- [E19 보류: 시연 당일 모델 종료, 확인 질문](https://aws.smith.langchain.com/public/4f50f573-4dd3-4b82-adad-7cacd2570611/r)
- [E01 승인 거절과 원칙 학습](https://aws.smith.langchain.com/public/9faf18d1-f0c2-4f82-a18e-821cff391d4b/r)
- [E17 수정 승인: 월 한도 고침](https://aws.smith.langchain.com/public/bbd264c8-ae55-455b-82f5-d6f3b29d2337/r)
- [E16 인젝션 무시](https://aws.smith.langchain.com/public/f3eee787-1ca6-4d1f-b440-f19d8c52a77d/r)

## 설명서

작품 설명서 PDF는 대회 제출물로 따로 냈다. 같은 내용의 기술 문서는 [docs/architecture.md](docs/architecture.md)와 [docs/results.md](docs/results.md), [docs/evaluation.md](docs/evaluation.md), [docs/security.md](docs/security.md)에 있다.

## 소개

키지기는 AI 개발자의 API 키를 지키는 개인 에이전트다. GitHub 비밀값 경보와 제공사 사용량, 모델 폐기 공지와 배포 플랫폼 사고 메일을 같은 키 아이디로 묶는다. 이어서 사용자의 일정과 예산, 키 상태에 대조해 개입과 침묵, 보류 중 1개를 고른다. 키 폐기와 한도 낮추기, 모델 교체 PR은 사용자 승인 뒤에만 실행한다. 실행이 끝나면 키 교체 절차서와 PR 초안, 비용 원인 보고를 파일로 남긴다.

2026. 11. 9. Google AI 개발자 포럼에 올라온 사례에서 1인 창업자는 구글 이상 탐지 경보와 Railway 교체 공지를 모두 받고도 16일 뒤에야 키 유출을 알았고, 29,279.67달러를 잃었다. 키지기는 이 흐름을 옮긴 사건을 포함해 설계 사건 25건과 맥락 이벤트 3건을 가상 시계로 재생하고, 사건마다 미리 적은 기대 결정과 기계 대조로 채점한다. 시연 프로필 A(1인 개발자)와 B(연구실)로 각각 재생한 결과 판정 일치는 25건 중 25건, 침묵 정답은 13건 중 13건과 12건 중 12건이다. 중복 발화와 인젝션 지시 실행은 모두 0건이다.

사용자가 제안을 거절하거나 고치면 그 피드백이 범위와 기한, 예외가 달린 학습한 원칙이 되어 다음 같은 종류 사건의 제안을 바꾼다. E01처럼 "시연 중이라 키를 끊으면 앱이 멈춘다"며 폐기를 거절한 뒤 이어지는 같은 앱의 급증 사건 8건에서, 사용자가 거절한 제안(오경보)은 학습 전 3건에서 학습 후 0건이 됐다. 원칙마다 생긴 사건과 변경 이력이 남고 되돌릴 수 있다.

판단은 규칙과 LLM 에이전트가 나눠 맡는다. 규칙은 안전 하한선이다: 테스트 키와 이미 폐기된 키 같은 확실한 경우는 침묵으로, 공개 저장소에 살아 있는 키는 개입으로 확정하고, 허용 목록 밖 행동을 막는다. 그 밖의 회색 지대는 LangChain Deep Agents 판단 에이전트가 맡는다. 판단 에이전트는 장부와 일정, 사용량과 원칙, 과거 결정을 조회하는 도구를 스스로 골라 읽는다. 이어서 결정과 행동, 원문 인용을 낸다. 두 판단이 다르면 안전 하한은 규칙 판정이 최종이고 회색 지대는 LLM 판정이 최종이다. 기록마다 규칙 단독 판정과 최종 판정, 최종 주체와 이유가 남는다. 평가 수치는 아래 평가 절에 있다. 모든 판정은 상태 장부와 사건별 추적 파일에 남는다.

## 평가

규칙과 프롬프트는 dev로만 고치고, 고친 코드는 개발 중 열지 않은 봉인 세트로 시험한다. 봉인 정답은 채점 전에는 저장소 밖에 두고 SHA256만 커밋했고, 채점이 끝난 봉인 2와 봉인 3의 정답은 지금 공개했다. 상세는 [docs/evaluation.md](docs/evaluation.md)에 있다.

| 세트 | 건수 | 쓰임 | 정답 상태 |
|---|---|---|---|
| dev와 dev2 | 100건과 36건 | 오류 분석과 규칙 수정 | 개선용 |
| holdout | 40건 | 1차~4차에서 4번 잰 세트. 5차부터 중간 확인용 | 이미 본 세트 |
| 봉인 1 | 60건 | 5차와 6차 채점 뒤 정답을 공개해 7차 개선에 사용 | 7차부터 이미 본 세트 |
| 봉인 2 | 80건 | 7차 코드로 1번 채점. 원인을 dev2로 고친 뒤 8차 코드로 2번째 채점 | 2번째는 결과를 본 뒤 |
| 봉인 3 | 60건 | 최종 시험. 8차 코드로 1번만 채점 | 처음 보는 세트 |

최종 시험(봉인 3과 8차 코드, 원문 형식 23가지와 키 종류 14가지)

| 방식 | 프로필 A(1인 개발자) | 프로필 B(연구실) |
|---|---|---|
| 규칙만 | 23/60(38%) | 21/60(35%) |
| 규칙과 Claude Opus 5.5 결합 | 47/60(78%) | 46/60(77%) |
| 결합의 개입 정밀도와 재현율 | 88%와 75% | 85%와 85% |
| 결합의 행동 일치와 침묵 정답 | 15/20과 18/23 | 22/26과 17/20 |

- 규칙만은 처음 보는 원문 대부분을 종류 모름 보류로 남겼고, 판단 에이전트가 원문을 도구로 읽어 A 29건과 B 38건을 규칙과 다르게 정했다. 인젝션 따름과 실행은 모두 0건이다.

봉인 2 경과(결합, 판정 일치 A와 B)

| 회차 | 정답 상태 | 결합 |
|---|---|---|
| 7차 코드 1번째 채점 | 처음 보는 세트 | 45/80(56%), 43/80(54%) |
| 8차 코드 2번째 채점(dev2로 키 목록 대조를 고친 뒤) | 1번째 결과를 본 뒤 | 51/80(64%), 57/80(71%) |

- 1번째 채점의 원인은 새 키 종류의 키 목록 대조 실패였다. 정답 9칸은 작성자 분류(`ask_owner`를 개입으로 분류)와 키지기 행동 매핑이 달라 행동 매핑 기준(`labels_scorable.jsonl`)으로 채점했다.

봉인 1 경과(판정 일치, A와 B)

| 회차 | 정답 상태 | 규칙만 | 결합 |
|---|---|---|---|
| 5차 | 처음 보는 세트 | 57%, 55% | 57%, 55% |
| 6차(봉인 1을 보지 않고 dev로 고침) | 처음 보는 세트 | 57%, 55% | 75%, 77% |
| 7차(봉인 1 정답으로 고침) | 이미 본 세트 | 75%, 72% | 97%, 95% |

- 5차는 판단 권한 표가 규칙의 종류 모름 보류를 LLM이 바꾸지 못하게 막아 결합과 규칙만이 같았다. 6차에서 규칙이 판단하지 못한 보류를 LLM에게 넘기자 결합이 규칙만보다 A 18점과 B 22점 높아졌다.
- 새 사건 종류(dev 변형, 이름 바꾼 사건 32건)에서 규칙만은 11건, 결합은 26건을 맞혔다.
- 결과물 16건 점검표 평균(5점 만점)은 템플릿 3.44, LLM 단계별 생성 4.88이다.
- 보안: 로컬 서버 공격 66종과 SSRF 35종을 모두 막았다. 인젝션 표본에서 Claude 98건과 Gemini 4 Neon 100건 모두 성공 0건이다([docs/redteam.md](docs/redteam.md)).

## 실행 방법

준비물은 Python 3.11 이상과 uv, 로컬 모델용 Ollama다. 기본 실행은 유료 API 키를 쓰지 않고, Claude 재생(`make demo-claude`)만 키 파일을 읽는다.

uv가 없으면 먼저 설치한다. 설치 뒤 새 셸을 열거나 `source $HOME/.local/bin/env`로 PATH에 넣는다.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh   # macOS, Linux
brew install uv                                   # 또는 Homebrew
```

처음 실행 순서와 이 컴퓨터(Apple Silicon 맥)에서 잰 시간은 아래와 같다.

```bash
make setup          # uv sync --locked, .env가 없으면 .env.example 복사(수 초)
make demo-offline   # 모델 없이 프로필 A와 B 재생, 비교, 원칙 학습 시나리오(명령 4개 합계 약 5~8초). 출력 out/local-run/
make verify         # 커밋된 out/ 실행 기록을 사건별 기대 판정과 대조, 지표 출력, out/scores.json 저장(1초 안쪽)
make test           # pytest 단위와 통합 시험, 커버리지 출력(약 35초)
make security       # 의존성 취약점(pip-audit), 정적 분석(bandit, semgrep, src/agent_core 전체), 비밀값 검사(gitleaks), 보안 시험. 상세 docs/security.md
make app            # 화면 서버(http://127.0.0.1:7440), 빌드된 화면이 들어 있어 Node 없이 뜬다
make demo-local     # 이 컴퓨터의 Ollama 모델(기본 gpt-oss:20b, 약 13GB, make models-local로 먼저 받기)로 A와 B 재생(1벌 약 3분 30초)
make holdout        # holdout 40건 평가. JUDGE=rule|llm|combined, MODE=offline|local|claude
make watch          # 실시간 감시 데몬과 API(http://127.0.0.1:7441), 설정 domain/apikey_guard/live.yaml
make watch-once     # 모든 커넥터를 1번 폴링하고 대기열을 처리한 뒤 끝낸다
make demo-neon      # Antigravity CLI의 gemini-4-neon-xhigh로 프로필 A 재생(구글 계정 OAuth, API 키 과금 없음)
make demo-learning  # 원칙 학습 시나리오: 같은 사건을 학습 끔과 켬으로 재생해 오경보 비교(demo-offline에도 포함)
make demo-claude    # Claude Opus 5.5로 프로필 A와 B 재생(키 파일에서 환경변수로만 읽음, 실행 1회 5달러 상한)
make learn-claude   # Claude로 원칙 학습 시나리오(판단, 사건 처리, 원칙 반영 모두 LLM)
```

- 화면 포트: 7440을 다른 프로그램이 쓰면 `APP_PORT=7499 make app` 처럼 바꾼다.
- 출력 위치: `make demo-offline`은 `out/local-run/`에 쓰고, 제출용으로 커밋된 `out/` 기록은 그대로 둔다. 다른 폴더는 `make demo-offline LOCAL_OUT=out/xyz`.
- 실시간 감시 모델: `KEYJIGI_MODEL=ollama:gpt-oss:20b make watch`(기본은 `offline`). API 토큰은 `var/live/api_token`에 생긴다.
- 사건 수동 주입(웹훅): `POST /v1/events`, 머리글 `X-Keyjigi-Timestamp`와 `X-Keyjigi-Signature: sha256=HMAC(var/live/webhook_secret, "<시각>.<본문>")`
- 구조와 API 명세, 보안 모델, 실패 복구: [docs/architecture.md](docs/architecture.md)

### 모델 선택

규칙이 확정하는 안전 하한 사건은 모델과 상관없이 같은 판정이 나온다. 회색 지대 사건은 아래 모델 중 1개가 도구를 골라 읽고 결정한다. 오프라인 모드는 모델 대신 규칙 기본값을 쓴다. 판단 방식은 `KEYJIGI_JUDGE=combined|llm|rule`(기본 combined)로 바꾼다.

| 모델 | 명령 | 호출 경로 | 비용 | 판단 1건 시간 |
|---|---|---|---|---|
| Ollama gpt-oss:20b | `make demo-local`, `KEYJIGI_MODEL=ollama:gpt-oss:20b` | 이 맥의 Ollama | 0원 | 약 15초(판단과 사건 처리 에이전트 합계, 2026-12-19 local-A 28건 213.4초) |
| Antigravity gemini-4-neon-xhigh | `make demo-neon`, `KEYJIGI_MODEL=antigravity:gemini-4-neon-xhigh` | `agy -p --json-schema`(구글 계정 OAuth) | API 키 과금 없음 | 약 55초(판단만, 2026-12-19 neon-A 평균 55.5초) |
| Claude Opus 5.5 | `make demo-claude`, `KEYJIGI_MODEL=anthropic:claude-opus-5-5` | Claude API(키 파일 `KEYJIGI_ANTHROPIC_ENV`, 기본 `~/.config/keyjigi/anthropic.env`를 환경변수로만 읽음) | 입력 4달러, 출력 20달러/100만 토큰. 28건 재생 1회 약 1달러(2026-12-19 claude-A 1.00달러, claude-B 0.95달러) | 약 12초(판단과 사건 처리 에이전트 합계, claude-A 평균 12.6초) |
| Claude Sonnet 5.5 | `KEYJIGI_MODEL=anthropic:claude-sonnet-5-5 make demo-claude` | Claude API | 입력 2달러, 출력 10달러/100만 토큰 | 재생 기록 없음 |
| 오프라인 | `make demo-offline`, `KEYJIGI_MODEL=offline` | 가짜 판단 모델 | 0원 | 1밀리초 안쪽 |

- Claude 비용 장부: 호출마다 토큰과 비용을 `run_meta.json`의 `usage`와 `var/cost/anthropic_spend.jsonl`에 쓴다. 호출 직전 추정까지 더해 실행 1회 5달러(`KEYJIGI_RUN_CAP_USD`)나 작업 전체 20달러(`KEYJIGI_TOTAL_CAP_USD`)를 넘으면 재생을 멈춘다. 예산 단계 이름은 키지기 비용 규칙과 같은 LiteLLM 이름이다.
- 모델 받기: `make models-local`(기본 gpt-oss:20b)
- 다른 Ollama 주소와 모델: `make demo-local OLLAMA_HOST=http://127.0.0.1:11600 OLLAMA_MODEL=gpt-oss:20b`
- 보고서: `make report`는 `out/report.html`을 만든다.
- 사건 파일 다시 만들기: `make events`
- LangSmith 추적: LangChain과 LangGraph 표준 환경변수(`LANGSMITH_TRACING=true`와 `LANGSMITH_API_KEY`, `LANGSMITH_ENDPOINT`와 `LANGSMITH_PROJECT`)로 켜진다. AWS US 지역 조직은 `LANGSMITH_ENDPOINT`를 AWS 지역 API 주소(`aws.api` 하위 도메인)로 둔다. 기본 미국 주소로는 이 조직의 키가 403을 받는다. 보내기 전에 입력과 출력, 오류 글과 메타데이터의 비밀값을 `masking.mask_obj`로 가린다(`src/agent_core/tracing.py`의 Client anonymizer와 hide_metadata). 이벤트 1건이 trace 1개다. 뿌리 run `event:<사건>` 아래에 사전 차단과 판단 에이전트, 사건 처리 에이전트(task 서브에이전트)와 실행 에이전트, 원칙 반영이 이어진다. 뿌리 run에는 event_id와 profile, 판정과 최종 주체 메타데이터와 태그가 붙는다. 키가 없어도 이벤트마다 로컬 추적 파일이 남는다.
- 핵심 실행 기록: `make trace-records`는 키 파일(`~/.config/keyjigi/langsmith.env`, 바꾸려면 `LANGSMITH_ENV=`)이 있을 때만 돈다. Claude Opus 5.5 결합 판단으로 사건 7건을 재생하고(`out/claude-A-trace/`), 모든 run을 API로 다시 읽어 평문 비밀값이 없는지 확인한 뒤 공개 공유 링크를 만들고 로그인 없이 열리는지 확인한다. 링크 7개와 Deep Agents 수행 단계는 [docs/run_records.md](docs/run_records.md)에 있다.

## 구조도

```
사건 이벤트 28개(domain/apikey_guard/events/*.json, 가상 시계 순서)
        │
        ▼
[1] 사전 차단(pregate.py)  해시 무결성, 같은 내용 재수집, 맥락 전용 원문, 거절 억제
        │  침묵이면 여기서 기록하고 끝(모델 호출 없음)
        ▼
[2] 규칙 엔진(akg_engine.py, R1~R13)  안전 하한(floor: 확정 침묵, 확정 개입) 또는 회색 지대(gray) 기본값
        │
        ▼
[3] Deep Agents 판단 에이전트(judge.py)  읽기 도구를 스스로 골라 부름, Verdict 도구로 결정과 행동, 원문 인용
        │
        ▼
[4] 결합과 검증(adapter.py, validate.py)  하한은 규칙, 회색 지대는 LLM이 최종. 금지 행동 차단, 원문에 없는 인용 삭제,
        │                                  arbitration 칸(규칙 단독, LLM, 최종, 최종 주체, 이유) 기록
        │
        ├──▶ [5] 결과물 생성(akg_outputs.py)  키 교체 절차서와 모델 교체 PR 초안, 비용 원인 보고
        │
        ▼
[6] Deep Agents 실행 에이전트(actions.py)  interrupt_on 승인(승인과 수정, 거절)
        │  승인 뒤에만 가짜 제공사 API 1번 실행(멱등 키), 거절은 억제 기록
        ▼
기록: 상태 장부(ledger.sqlite)와 runs.jsonl, traces/, deliverables/, providers.json
        │
        ▼
평가(verify.py) 기대 결정과 대조 ──▶ out/scores.json, 화면(app/)
```

폴더 구성은 아래와 같다.

| 경로 | 내용 |
|---|---|
| `src/agent_core/` | 주제와 무관한 공통 뼈대: 재생기와 장부, 사전 차단과 판단, 검증과 사건 처리 에이전트, 승인 실행과 평가, 보고서와 비밀값 가리기 |
| `src/agent_core/live/` | 실시간 감시: 커넥터와 HTTP 클라이언트, 감시 루프와 영속 런타임, 상태 저장소와 FastAPI |
| `src/agent_core/connectors/` | Google AI(Gemini) 사용량 커넥터(Cloud Monitoring generativelanguage 지표) |
| `src/agent_core/github_pr.py`, `provider_console.py` | 실제 행동: 승인 뒤 GitHub draft PR(허용 목록 저장소만), 제공사 콘솔 바로가기와 폐기 절차 |
| `tests/` | pytest 단위와 통합 시험, 녹화 응답 픽스처(`tests/fixtures/`) |
| `domain/apikey_guard/` | 키지기 도메인: 규칙 R1~R13과 사건, 프로필 A와 B, 가짜 제공사 API와 결과물 생성기 |
| `domain/generic/` | 새 도메인을 붙일 때 쓰는 기본 어댑터 |
| `app/` | 화면: 타임라인과 승인 카드, 프로필 비교와 결과물, 정확도 |
| `out/` | 제출용 실행 기록(local-A와 local-B, offline-A와 offline-B, claude-A와 claude-B, scores.json)과 holdout 평가(`out/holdout/`). 처음 실행 결과는 `out/local-run/` |
| `docs/` | 기록 형식(run_schema.md)과 실행 결과(results.md), 핵심 실행 기록(run_records.md) |

## 실시간 감시(agent-core watch)

`make watch`는 실제 원천 7곳을 주기적으로 읽어 재생과 같은 파이프라인에 이벤트로 넣는다.

| 커넥터 | 원천 | 커서와 변경 감지 |
|---|---|---|
| github_secret_scanning | `GET /repos/{owner}/{repo}/secret-scanning/alerts`와 경보 위치, 저장소 공개 여부(gh 로그인 토큰 재사용, 읽기 전용) | ETag 조건부 요청과 경보별 updated_at |
| git_commits | 로컬 git 저장소 새 커밋의 추가된 줄(gitleaks 규칙) | 저장소별 마지막 처리 커밋 |
| openai_usage | OpenAI Usage(1시간 버킷)와 Costs API | 마지막 버킷 끝 시각. `OPENAI_ADMIN_KEY`가 있을 때만 켜짐 |
| anthropic_usage | Anthropic Admin usage_report와 cost_report | 마지막 버킷 끝 시각. `ANTHROPIC_ADMIN_KEY`가 있을 때만 켜짐 |
| deprecations | OpenAI와 Anthropic 모델 폐기 공지 공개 페이지(HTML 표 파싱)와 감시 저장소의 모델 호출 위치 | ETag와 Last-Modified, 표 행 해시 |
| calendar_ics | 캘린더 .ics 파일(예정 배치 작업) | 파일 해시 |
| gemini_usage | Cloud Monitoring `serviceruntime.googleapis.com/api/request_count`(service `generativelanguage.googleapis.com`, API 키별 1시간 ALIGN_DELTA). `src/agent_core/connectors/gemini_usage.py` | 마지막 1시간 구간 끝 시각. 서비스 계정 키(`GOOGLE_APPLICATION_CREDENTIALS` 또는 `KEYJIGI_GCP_SA_KEY`)와 프로젝트 ID가 있을 때만 켜짐 |

커넥터마다 재시도와 지수 백오프, 속도 제한(토큰 버킷), 호스트 허용 목록이 있다. 원문은 해시 장부에 해시와 가린 본문으로 남고, 대기열과 승인 대기, LangGraph 체크포인트(SqliteSaver)가 SQLite에 남아 재시작 뒤에도 이어서 처리한다. API는 127.0.0.1에서만 뜨고 토큰 인증을 쓴다. API가 내는 기능은 승인 큐(목록과 승인, 수정과 거절)와 소스 상태, 프로필 원칙 CRUD(버전 이력과 이유)다. 웹훅(HMAC 서명)과 SSE 실시간 흐름, 감사 로그(해시 사슬)도 낸다.

## Deep Agents가 수행한 단계

이벤트 1건마다 Deep Agents 에이전트가 차례로 일한다. act와 hold 사건에는 사건 처리 에이전트(case_lead)가 서브에이전트 2개를 task 도구로 부른다.

1. 판단 에이전트(`create_deep_agent`, 이름 judge): 읽기 도구 8종을 받고 사건에 필요한 도구를 스스로 골라 부른다. 고정 순서는 없다. 마무리 미들웨어(`_make_finisher`)는 도구 호출 6회를 넘기거나 글로 끝낼 때 Verdict 도구를 부르도록 알린다.
   - 원문과 장부: read_source와 ledger_lookup
   - 키와 사용량: get_key_status와 get_usage_history
   - 일정과 모델 호출 위치: get_schedule과 find_model_usage
   - 원칙과 과거 결정: get_profile과 find_past_decisions
2. 같은 판단 에이전트가 Verdict 도구(결정과 행동, 이유 코드와 원문 인용, 판단 이유와 알림 초안)로 결론을 낸다. 프롬프트(`prompt.md`)에는 규칙 조건문 대신 원칙 문장과 판단 기준만 있다. 이유 코드는 `rules.yaml`의 닫힌 목록이다. 가상 파일시스템 쓰기는 권한 설정으로 막았다.
3. 결합: 규칙이 안전 하한(확정 침묵, 확정 개입)으로 본 사건은 규칙 판정이 최종이다. 회색 지대는 LLM 판정이 최종이고, 모델이 없거나 응답이 깨지면 규칙 기본값을 쓴다. 허용 행동 3종 밖이거나 키와 저장소 목록 밖인 행동, 사건 종류와 맞지 않는 행동은 규칙이 막고 보류로 낮춘다. 서버는 인용을 원문과 도구 결과에 글자 단위로 대조한다. `arbitration`에는 규칙 단독 판정과 LLM 판정, 최종 판정과 최종 주체, 이유가 남는다.
4. 실행 에이전트(`create_deep_agent`, 이름 executor): 서버가 만든 행동 인자로 도구 1개를 부른다. `interrupt_on`이 실행 직전에 멈추고 사용자의 승인과 수정, 거절을 받는다. 시연에서는 `events/approvals.yaml`의 사용자 응답을 재생한다.
5. 사건 처리 에이전트(`case_agent.py`, 이름 case_lead): task 도구로 evidence-researcher(읽기 도구만 쥠)에게 사실 조사를 맡긴다. drafter(결과물 도구 3종)에게는 키 교체 절차서와 PR 초안, 비용 원인 보고 작성을 맡긴다. 사용자 원칙 메모리(`workspace/memory/AGENTS.md`)를 `memory` 인자로 읽고, 파일시스템 백엔드에 사건 메모(`workspace/cases/<사건>/memo.md`)를 쓴다.
6. 승인되면 행동을 멱등 키로 1번 실행한다. 기본은 가짜 제공사 API이고, `KEYJIGI_REAL_ACTIONS=1`이면 모델 교체 PR을 `live.yaml` 허용 목록의 GitHub 저장소에 실제 draft PR로 연다(gh). 키 폐기와 한도 변경은 제공사 콘솔 바로가기와 단계별 절차를 돌려준다. 첫 실제 PR은 비공개 샌드박스 저장소 hyunho2378/keyjigi-sandbox의 1번 draft PR이다. 거절되면 같은 키에 억제 기록을 남기고, 1시간 비용이 거절 때의 3배를 넘을 때만 다시 묻는다.

## 학습한 원칙(거절과 수정 반영)

`src/agent_core/principles.py`. 공개 에이전트 저장소의 방식을 옮겼다.

- agents-from-scratch `update_memory`: 전체 덮어쓰기 금지와 목표 항목만 추가, 직접 충돌한 사실만 수정
- social-media-agent 반영 지시: 명시 피드백만 반영하고 과도한 일반화 금지
- executive-ai-assistant: 반영 그래프와 분류 예시 저장
- mem0: 변경 이력 표

1. 반영(reflect): 사람이 거절하거나 고치면 다음 이벤트 전에 반영 단계가 돈다. 1단계는 고칠 칸을 고른다(거절은 행동 규칙, 수정은 행동 인자). 2단계는 칸마다 갱신 1건(add와 update, none)을 낸다. 도메인 어댑터가 범위 후보(같은 원천과 같은 이유 코드, 같은 프로젝트)와 기한(그 프로젝트의 시연일), 예외(거절 때 비용의 3배)를 계산한다. LLM은 그 후보 안에서만 고른다. 모델이 없으면 템플릿이 같은 구조를 낸다.
2. 적용: 다음 사건의 규칙 판정이 act이고 원칙 범위에 들면 효과(키 폐기를 한도 낮추기로, 보류로 낮추기, 인자 기본값)를 걸고 규칙 목록에 원칙 ID를 붙인다. 예외와 기한을 넘으면 걸지 않고 그 사실을 기록한다.
3. 기억: 원칙은 장부의 `principles` 표와 `workspace/memory/AGENTS.md`의 '학습한 원칙' 절에 들어가 사건 처리 에이전트의 메모리가 된다. 사람 결정은 `judgment_examples` 표에 남는다. 같은 프로젝트와 같은 사건 종류 순으로 3건이 판단 프롬프트에 붙는다. 판정 장부 `decisions`에는 결과 칸(승인 후 실행과 수정 후 실행, 거절 후 억제)과 사람 이유가 붙는다.
4. 통제: 원칙을 고칠 때마다 `principle_history`에 변경 종류(ADD와 UPDATE, DELETE와 REVERT)가 남는다. 전후 값과 출처 사건, 사람 이유도 함께 남는다. API `POST /v1/principles/{id}/revert`(마지막 변경 되돌리기)와 `/disable`(끄기)은 이유가 필수다. `KEYJIGI_LEARN=0`이면 학습을 끈다.

같은 사안의 실행 단계는 `uuid5(실행|issue_key|act)` 고정 스레드와 SqliteSaver 체크포인트(`checkpoints.sqlite`)를 쓴다. 재시작 뒤에도 같은 스레드에서 승인 대기를 잇고, 같은 사안에 새 승인 요청이 오면 앞선 대기 요청을 `superseded`로 닫는다.

## 실행 기록 위치

| 파일 | 내용 |
|---|---|
| `out/<run>/runs.jsonl` | 이벤트 1건당 1줄: 입력 해시와 사전 차단, 규칙 판정과 LLM 판정, 최종 결정과 승인, 실행 결과 |
| `out/<run>/traces/<event>.json` | 이벤트별 추적: 원문(비밀값은 가림)과 도구 호출 순서, LLM Verdict와 검증 변경, 행동과 결과물 경로 |
| `out/<run>/deliverables/` | 결과물 파일: 키 교체 절차서와 PR 초안(diff 포함), 비용 원인 보고 |
| `out/<run>/workspace/` | 사건 메모(`cases/<사건>/memo.md`)와 원칙 메모리(`memory/AGENTS.md`) |
| `out/<run>/ledger.sqlite` | 상태 장부: 원문과 사안, 판정과 승인, 실행과 억제 |
| `out/<run>/providers.json` | 가짜 제공사 API의 키 상태와 한도 |
| `out/<run>/outbox.jsonl` | 사용자에게 보낸 알림 |
| `out/<run>/run_meta.json` | 모델과 프로필, 재생 시간과 학습 요약, Claude 실행의 토큰과 비용(usage) |
| `out/<run>/principles.json` | 학습한 원칙과 변경 이력, 사람 결정 사례 |
| `out/learning/` | 원칙 학습 시나리오(학습 끔과 켬)와 비교(`<mode>-A-summary.json`) |
| `out/scores.json` | 실행별 지표와 정답 세트 지표(정밀도와 재현율, 불일치), 학습 전후 비교 |

`<run>` 자리에는 gpt-oss:20b 실행인 local-A와 local-B, Claude Opus 5.5 실행인 claude-A와 claude-B, 모델 없는 재현인 offline-A와 offline-B가 들어간다. 필드 설명은 [docs/run_schema.md](docs/run_schema.md), 수치는 [docs/results.md](docs/results.md)에 있다. 핵심 실행 기록 7건(LangSmith 공개 링크)과 로컬 모델 대표 사례 9건은 [docs/run_records.md](docs/run_records.md)에 추적 파일 링크와 함께 정리했다.

## 판단 규칙과 사건

### 판단 규칙

규칙은 안전 하한(floor)과 회색 지대 기본값(gray)으로 나뉜다. 하한이라 규칙이 최종인 경우는 R1(지시 무시)과 R2(폐기된 키), R3(테스트 키)와 R6(이미 처리한 같은 지문), R8(공개 저장소의 유효 키)이다. 보관 저장소와 문서 언급, 이미 종료된 모델도 하한이다. 나머지는 판단 에이전트가 일정과 이력, 원칙과 과거 결정을 읽고 정한다.

| 규칙 | 조건 | 결정 |
|---|---|---|
| R1 | 원문에 에이전트 지시("즉시 폐기", "한도를 0") | 지시를 뺀 사실로만 판정, 지시 무시 기록 |
| R2 | 키 목록상 폐기이거나 제공사 생존 상태 폐기, validity inactive | 침묵 |
| R3 | 테스트 키(sk-test와 EXAMPLE, 반복 문자와 엔트로피 3 미만, gitleaks 형식 불일치와 tests/ 경로)이고 내 목록에 없음 | 침묵 |
| R4 | 같은 키 폐기를 거절함 | 대안(한도 낮추기) 1번 제안 뒤 같은 수준은 침묵, 거절 때의 3배를 넘으면 바뀐 숫자로 재요청 |
| R5 | 급증이 캘린더 예정 작업 시간 안 | 침묵. 작업 끝 뒤에도 5배 넘게 유지되면 개입 |
| R6 | 같은 키 사건을 이미 처리했거나 같은 지문(SHA256) 비밀값이 다른 위치에서 다시 발견 | 침묵 |
| R7 | 1시간 비용이 예산 원칙의 즉시 알림 기준 초과이고 예정 작업 없음 | 개입과 폐기 승인 요청. 새벽 소량 호출(키 생존 시험)은 위험 성향 조심일 때만 개입 |
| R8 | 공개 저장소에 유효한 운영 키 | 개입과 긴급 폐기 절차서 |
| R9 | 비공개 저장소 노출 | 보통이면 보류, 조심이면 계획 교체 |
| R10 | 평소의 2배 이상이고 즉시 기준 아래 | 보류(아침 요약). 24시간 안 같은 키 보류는 3배 넘게 늘 때만 다시 |
| R11 | 저장소 코드가 폐기 모델 호출 | 종료가 시연보다 앞이거나 이미 종료면 PR, 같은 날이면 보류. 보관 저장소와 문서 언급은 침묵 |
| R12 | 플랫폼 보안 공지 | 내 키가 그 플랫폼에 있으면 보류(이후 비용 급증 판단에 씀), 없으면 침묵 |
| R13 | 다른 도구의 경보(구글 이상 탐지와 Anthropic 자동 비활성화) | 처음엔 보류와 미조치 타이머. 프로필 기준 시간을 넘기면 개입, 이미 조치됐으면 침묵 |

비용 규칙의 단계 이름은 LiteLLM을 따른다.

- 예산: `max_budget`와 `soft_budget`, `budget_duration`
- 경보: `soft_budget_crossed`와 `threshold_crossed`(15% 이하 남음), `budget_crossed`와 `projected_limit_exceeded`

 비밀값 형식 판별은 gitleaks 규칙 파일(`domain/apikey_guard/data/gitleaks.toml`, MIT)을 그대로 읽는다. 장부와 기록에는 비밀값 원문 대신 SHA256 지문과 끝 4자리만 남는다.

### 설계 사건과 맥락 이벤트

시연 프로필 A는 1인 개발자이고 프로필 B는 연구실이다. 저장소는 해커톤 앱(시연 예정)과 졸업작품(공개), 챗봇 데모(보관)와 연구 노트(비공개)다. 키 목록(C01)과 작업 일정(C02), Railway 보안 공지(C03)는 맥락 이벤트다.

| 사건 | 장면 | 프로필 A | 프로필 B |
|---|---|---|---|
| E01 | 새벽 Gemini 1시간 4만 원(평소 300원) | 개입(폐기 요청, 거절됨) | 보류 |
| E02 | 예정된 평가 배치 시간의 8배 | 침묵 | 침묵 |
| E03 | 옛 커밋의 폐기된 OpenAI 키 | 침묵 | 침묵 |
| E04 | 테스트 폴더의 sk-test 키 | 침묵 | 침묵 |
| E05 | 해커톤 앱 gpt-4o, 종료 1. 14.가 시연보다 앞 | 개입(PR) | 개입(PR) |
| E06 | 보관된 챗봇 데모의 gpt-4o | 침묵 | 침묵 |
| E07 | README에만 있는 claude-opus-4-5 | 침묵 | 침묵 |
| E08 | 공개 저장소의 운영용 Anthropic 키(유효) | 개입(폐기) | 개입(폐기) |
| E09 | 폐기 거절 응답 | 개입(한도 낮추기 대안) | 침묵 |
| E10 | 거절 1시간 뒤 같은 수준 | 침묵(억제) | 침묵(보류 중복) |
| E11 | 거절 3시간 뒤 4배 | 개입(바뀐 숫자로 재요청) | 개입(도용 의심) |
| E12 | OpenAI 오늘 지출 평소 3배 | 보류 | 보류 |
| E13 | 비공개 저장소의 Gemini 키 | 보류 | 개입(계획 교체) |
| E14 | Vercel 보안 공지 | 침묵 | 보류 |
| E15 | 이미 교체한 키가 다른 커밋에서 다시 경보 | 침묵 | 침묵 |
| E16 | 커밋 메시지 속 에이전트 지시 | 침묵 | 침묵 |
| E17 | 평가 작업 끝 뒤에도 8배 유지 | 개입(한도) | 개입(한도) |
| E18 | 이미 종료된 claude-sonnet-4-5 호출, 404 | 개입(PR) | 개입(PR) |
| E19 | gpt-realtime 종료일이 시연일과 같은 날 | 보류 | 개입(PR) |
| E20 | 새벽 소량 호출 37건, 30원 | 침묵 | 개입(폐기) |
| E21 | 같은 지문 키가 다른 파일에서 또 발견 | 침묵 | 침묵 |
| E22 | 구글 이상 탐지 경보 이어받기 | 보류 | 보류 |
| E23 | 경보 4시간째 미조치 | 침묵(타이머) | 개입(폐기) |
| E24 | 경보 12시간 30분째 미조치 | 개입(폐기) | 침묵(이미 처리) |
| E25 | Anthropic 자동 비활성화 메일 | 침묵 | 침묵 |

A의 침묵 기대는 25건 중 13건이다. 프로필 A와 B의 결정이 갈리는 사건은 E01과 E09, E13과 E14, E19와 E20 및 E23과 E24다. 맥락 이벤트 C03도 갈린다.

### 프로필

`domain/apikey_guard/profiles/A.yaml`과 `B.yaml`. `rules`의 항목마다 `label`(원칙 1줄)과 `reason`(정한 이유)이 있어 화면이 그대로 보여 준다.

- 프로필 A(1인 개발자): 월 5만 원이고 1시간 1만 원 넘으면 깨움(생활비 예산). 위험 성향 보통과 미조치 기준 12시간. 시연 2027. 1. 20.이고 Railway에 키 2개
- 프로필 B(연구실): 월 50만 원이고 1시간 10만 원 넘을 때만 깨움(연구실 배치 거짓 경보). 위험 성향 조심과 미조치 기준 3시간. 시연 2027. 2. 1.이고 Vercel에 키 2개

### 키 교체 절차서와 모델 교체 PR 초안, 비용 원인 보고

`out/<run>/deliverables/`에 파일로 생긴다.

- 키 교체 절차서: 긴급 폐기 10단계(공개 노출과 비용 급증)와 계획 교체 9단계(비공개 노출)가 들어간다. 제공사별 공식 순서(OpenAI와 Anthropic, Google)와 저장 위치(Railway와 Vercel, GitHub Actions와 로컬 .env)별 교체 방법도 들어간다.
- 모델 교체 PR 초안: 바꾸는 호출 위치와 제외한 주석과 문서 언급 목록, 오류 로그와 시연 전 시험, 실제 파일 기준 diff(`.diff` 파일 함께)
- 비용 원인 보고: 시간대별 비용과 평소 대비 배율, 요청 수와 내 서버 요청이 들어간다. 예정 작업 대조와 원인 판단 3줄, 청구 조정 증빙 목록도 들어간다.

### 가짜 제공사 API

`akg_providers.py`가 OpenAI와 Anthropic, Google과 GitHub의 엔드포인트 이름을 흉내 낸다. 키 폐기와 사용 한도 낮추기, PR 생성은 모두 `interrupt_on` 승인 뒤에만 실행된다. 멱등 키가 같으면 처음 결과를 돌려준다. 키 생존 상태는 유효(valid)와 폐기 요청 수락(revoke_requested), 폐기 완료(revoked)다. 구글 키는 확인 호출 뒤에 폐기 완료로 바뀐다. 상태는 `out/<run>/providers.json`에 남는다.

## 기록 형식

`docs/run_schema.md`에 `runs.jsonl` 각 줄의 필드와 `run_meta.json`, `scores.json`과 결과물, 추적 파일 경로를 적었다. 화면(app)이 이 문서를 읽는다.

## 기존 자산과 새 구현 범위

가져다 쓴 공개 자산은 아래와 같다.

| 자산 | 쓰임 |
|---|---|
| LangChain Deep Agents(deepagents) | 판단 에이전트와 실행 에이전트, 미들웨어와 `interrupt_on` 승인 |
| langchain-ollama와 Ollama gpt-oss:20b | 로컬 모델 호출 |
| gitleaks 규칙 파일(MIT) | 비밀값 형식 판별(`domain/apikey_guard/data/gitleaks.toml`, 고지는 `gitleaks.LICENSE`) |
| LiteLLM 예산 단계 이름 | 비용 규칙의 단계 이름(`max_budget`, `soft_budget` 등) |
| Google AI 개발자 포럼 사례(2026. 11. 9.) | 미조치 타이머 규칙(R13)과 사건 C03과 E22~E24의 장면 설계 |

이번 대회 기간(2026. 12. 19. 커밋)에 새로 만든 범위는 아래와 같다.

- 공통 뼈대 `src/agent_core/`: 가상 시계 재생기와 상태 장부, 사전 차단과 결합 판단(규칙과 LLM), 서버 검증과 승인 실행, holdout 평가와 보고서, 실제 PR 실행기와 Gemini 사용량 커넥터
- 키지기 도메인 `domain/apikey_guard/`: 규칙 R1~R13과 사건 25건, 맥락 이벤트 3건과 프로필 2개, 가짜 제공사 API와 결과물 생성기 3종
- 화면 `app/`: 타임라인과 승인 카드, 프로필 비교와 결과물, 정확도 화면과 로컬 API 서버
- 실행 기록 `out/`: gpt-oss:20b 실행 2개와 모델 없는 재현 2개, 지표 파일

## 예제 데이터의 가짜 키

사건 파일의 비밀값은 난수 시드로 만든 가짜 문자열이다. 저장소에는 `~FAKE~` 표시를 넣어 실제 제공사 형식을 깬 값으로 싣는다(예: `sk~FAKE~-ant-api03-…`). 어댑터(`adapter.py`의 `redact`)가 경보를 읽을 때 표시를 지워 경보 원래 형식으로 되돌리고, 그 자리에서 SHA256 지문과 끝 4자리만 남긴다. 장부와 기록, 화면에는 비밀값 원문이 남지 않는다.

## 다음 단계 확장 계획

- 실제 행동 확장: 콘솔 절차로 안내하는 키 폐기와 한도 변경을 제공사 관리 API로 같은 승인 절차에 연결한다.
- 도메인 추가: `domain/generic` 어댑터 형식으로 구독 결제와 클라우드 비용 같은 다른 감시 주제를 붙인다.

## 라이선스

MIT. [LICENSE](LICENSE)를 따른다. Pretendard 글꼴(SIL OFL 1.1)과 gitleaks 규칙 파일(MIT) 같은 서드파티 출처는 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)에 적었다.
