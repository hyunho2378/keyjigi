UV := $(shell command -v uv 2>/dev/null || echo $(HOME)/.local/bin/uv)
RUN := $(UV) run --no-sync agent-core
unexport VIRTUAL_ENV

# 로컬 무료 모델(Ollama). 바꾸려면 make demo-local OLLAMA_MODEL=qwen3:30b-a3b
OLLAMA_MODEL ?= gpt-oss:20b
OLLAMA_HOST ?= http://127.0.0.1:11434
OLLAMA ?= $(shell command -v ollama 2>/dev/null || echo /Applications/Ollama.app/Contents/Resources/ollama)
export OLLAMA_MODEL OLLAMA_HOST

.PHONY: eval-dev eval-sealed score-sealed trace-records holdout security security-tools sbom lock-export demo-learning demo-claude demo-claude-check learn-claude app setup events demo-offline demo-local demo-neon models-local demo verify report rehash all test watch watch-once serve

setup:
	$(UV) sync --locked
	@test -f .env || cp .env.example .env

events:            ## 사건 이벤트 파일 다시 만들기(domain/apikey_guard/make_events.py)
	$(UV) run --no-sync python domain/apikey_guard/make_events.py

# 처음 실행 결과는 out/local-run/ 에 쓴다(커밋된 out/ 기록을 덮어쓰지 않는다). 바꾸려면 make demo-offline LOCAL_OUT=out/xyz
LOCAL_OUT ?= out/local-run

demo-offline:      ## 가짜 모델로 프로필 A와 B 재생, 비교, 원칙 학습 시나리오(학습 끔과 켬). 출력 out/local-run/
	AGENT_CORE_OUT=$(LOCAL_OUT) $(RUN) replay --mode offline --profile A
	AGENT_CORE_OUT=$(LOCAL_OUT) $(RUN) replay --mode offline --profile B
	AGENT_CORE_OUT=$(LOCAL_OUT) $(RUN) compare --mode offline
	AGENT_CORE_OUT=$(LOCAL_OUT) $(RUN) learn --mode offline

# 처음 보는 사건 40건(domain/apikey_guard/holdout/) 평가. JUDGE=rule|llm|combined, MODE=offline|local|claude
JUDGE ?= combined
MODE ?= offline
holdout:           ## holdout 40건을 프로필 A와 B로 재생하고 정답(labels.jsonl)과 대조. 출력 out/holdout/
	$(RUN) holdout --mode $(MODE) --profile A --judge $(JUDGE)
	$(RUN) holdout --mode $(MODE) --profile B --judge $(JUDGE)

# 평가 3단(docs/evaluation.md): dev 는 개선용(학습 70, 검증 30), holdout 은 중간 확인용, sealed 는 최종 시험용
eval-dev:          ## dev 100건을 프로필 A와 B로 재생하고 정답과 대조(학습용과 검증용 따로). 출력 out/dev/
	$(RUN) holdout --set dev --mode $(MODE) --profile A --judge $(JUDGE) --tag=$(TAG)
	$(RUN) holdout --set dev --mode $(MODE) --profile B --judge $(JUDGE) --tag=$(TAG)

# 봉인 세트 채점. 정답 파일은 저장소 밖 경로로만 받는다. 규칙과 프롬프트는 바꾸지 않고 재생과 채점만 한다
# make eval-sealed LABELS=/경로/labels.jsonl [MODE=offline|local|neon|claude] [JUDGE=combined|rule|llm]
LABELS ?=
TAG ?=
eval-sealed:       ## 봉인 세트(domain/apikey_guard/sealed/events)를 A와 B로 재생한 뒤 LABELS 정답 파일로 채점. 출력 out/sealed/
	@test -n "$(LABELS)" || { echo "LABELS=<정답 파일 경로> 가 필요하다"; exit 2; }
	@test -f "$(LABELS)" || { echo "정답 파일이 없다: $(LABELS)"; exit 2; }
	$(RUN) holdout --set sealed --mode $(MODE) --profile A --judge $(JUDGE) --tag=$(TAG)
	$(RUN) holdout --set sealed --mode $(MODE) --profile B --judge $(JUDGE) --tag=$(TAG)
	$(RUN) score-sealed --labels "$(LABELS)" --runs out/sealed/$(JUDGE)-$(MODE)-A$(TAG),out/sealed/$(JUDGE)-$(MODE)-B$(TAG)

score-sealed:      ## 이미 재생한 봉인 세트 기록(out/sealed/*)을 LABELS 정답 파일로 채점만 한다
	@test -n "$(LABELS)" || { echo "LABELS=<정답 파일 경로> 가 필요하다"; exit 2; }
	$(RUN) score-sealed --labels "$(LABELS)"

demo-learning:     ## 원칙 학습 시나리오만(E01 거절이 원칙이 된 뒤 같은 종류 사건의 판단 변화, 오경보 수)
	AGENT_CORE_OUT=$(LOCAL_OUT) $(RUN) learn --mode offline

# Claude API(키는 KEYJIGI_ANTHROPIC_ENV 가 가리키는 파일에서 환경변수로만 읽는다). 실행 1회 5달러, 전체 20달러 하드 가드
KEYJIGI_MODEL ?= anthropic:claude-opus-5-5
demo-claude-check: ## Claude 로 사건 3건(E01, E05, E08)과 맥락 3건만 시험 재생
	KEYJIGI_MODEL=$(KEYJIGI_MODEL) EVENTS_ONLY=E01,E05,E08 RUN_SUFFIX=-check3 $(RUN) replay --mode claude --profile A

demo-claude:       ## Claude(기본 Opus 5.5, 사건 처리 에이전트 LLM 포함)로 프로필 A와 B 전체 재생, 비교
	KEYJIGI_MODEL=$(KEYJIGI_MODEL) $(RUN) replay --mode claude --profile A
	KEYJIGI_MODEL=$(KEYJIGI_MODEL) $(RUN) replay --mode claude --profile B
	$(RUN) compare --mode claude

learn-claude:      ## Claude 로 원칙 학습 시나리오(반영 LLM 포함)
	KEYJIGI_MODEL=$(KEYJIGI_MODEL) $(RUN) learn --mode claude

# LangSmith 추적(표준 환경변수 LANGSMITH_TRACING, LANGSMITH_API_KEY, LANGSMITH_ENDPOINT, LANGSMITH_PROJECT).
# 키 파일이 있을 때만 돈다. 키는 파일에서 이 프로세스 환경변수로만 읽고, 보내기 전에 비밀값을 가린다
LANGSMITH_ENV ?= $(HOME)/.config/keyjigi/langsmith.env
TRACE_ANTHROPIC_ENV ?= $(HOME)/.config/keyjigi/anthropic.env
trace-records:     ## 핵심 실행 기록 7건(Claude Opus 5.5 결합 판단)을 LangSmith 로 추적하고 공개 공유 링크 만들기. 출력 out/claude-A-trace/
	@if [ ! -f "$(LANGSMITH_ENV)" ]; then echo "# LangSmith 키 파일이 없어 건너뛴다: $(LANGSMITH_ENV)"; else \
	  KEYJIGI_LANGSMITH_ENV="$(LANGSMITH_ENV)" KEYJIGI_ANTHROPIC_ENV="$(TRACE_ANTHROPIC_ENV)" KEYJIGI_MODEL=$(KEYJIGI_MODEL) \
	  KEYJIGI_COST_LEDGER=var/cost/trace_records_spend.jsonl KEYJIGI_RUN_CAP_USD=2 KEYJIGI_TOTAL_CAP_USD=5 \
	  $(RUN) trace-records --mode claude --profile A; fi

models-local:      ## 로컬 모델 받기(무료)
	$(OLLAMA) pull $(OLLAMA_MODEL)

demo-local:        ## 이 컴퓨터의 Ollama 모델로 프로필 A와 B 재생, 비교(유료 API 호출 없음)
	$(RUN) replay --mode local --profile A
	$(RUN) replay --mode local --profile B
	$(RUN) compare --mode local

demo-neon:         ## 안티그래비티 CLI(구글 계정 OAuth)의 gemini-4-neon-xhigh 로 프로필 A 재생(API 키 과금 없음)
	CASE_AGENT_LLM=0 $(RUN) replay --mode neon --profile A

demo:              ## 유료 API 모델(.env 의 키가 있을 때만)
	$(RUN) replay --mode live --profile A
	$(RUN) replay --mode live --profile B
	$(RUN) compare --mode live

verify:            ## out/*/runs.jsonl 을 기대 판정과 대조, 지표 출력과 out/scores.json 저장
	$(RUN) verify

report:
	$(RUN) report

rehash:
	$(RUN) rehash

all: demo-offline demo-local verify report

app:               ## 화면(app/)
	$(MAKE) -C app app

test:              ## 단위와 통합 시험(pytest), 커버리지 출력
	$(UV) run --no-sync pytest -q --cov=src/agent_core --cov=domain/apikey_guard --cov-report=term-missing:skip-covered --cov-report=xml

watch:             ## 실시간 감시 데몬과 API(http://127.0.0.1:7441). 설정 domain/apikey_guard/live.yaml, 상태 var/live
	$(RUN) watch --serve

watch-once:        ## 모든 커넥터를 1번 폴링하고 대기열을 처리한 뒤 끝낸다
	$(RUN) watch --once

# ----- 보안 점검(make security) -----
# 도구는 버전을 고정해 uvx 로 돌린다. gitleaks 는 릴리스 압축 파일의 SHA256 을 확인한 뒤 .tools/ 에 둔다.
GITLEAKS_VERSION := 8.30.1
GITLEAKS_SHA256_darwin_arm64 := b40ab0ae55c505963e365f271a8d3846efbc170aa17f2607f13df610a9aeb6a5
GITLEAKS_SHA256_linux_x64 := 551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb
GL_PLATFORM := $(shell uname -s | tr A-Z a-z)_$(shell uname -m | sed -e 's/x86_64/x64/' -e 's/aarch64/arm64/')
GITLEAKS ?= $(shell command -v gitleaks 2>/dev/null || echo .tools/gitleaks)
# UV 가 경로 없이 이름만(uv) 오면 PATH 의 uvx 를 쓴다
UVX := $(if $(findstring /,$(UV)),$(dir $(UV))uvx,uvx)
BANDIT := $(UVX) bandit@1.9.4
PIP_AUDIT := $(UVX) pip-audit@2.10.1
SEMGREP := $(UVX) semgrep@1.190.0
CYCLONEDX := $(UVX) --from cyclonedx-bom==9.0.2 cyclonedx-py
SEMGREP_EXTRA ?=

security-tools:    ## gitleaks 받기(SHA256 확인)
	@test -x .tools/gitleaks || { mkdir -p .tools && \
	  curl -sSL -o .tools/gl.tgz https://github.com/gitleaks/gitleaks/releases/download/v$(GITLEAKS_VERSION)/gitleaks_$(GITLEAKS_VERSION)_$(GL_PLATFORM).tar.gz && \
	  echo "$(GITLEAKS_SHA256_$(GL_PLATFORM))  .tools/gl.tgz" | shasum -a 256 -c - && \
	  tar -xzf .tools/gl.tgz -C .tools gitleaks && rm .tools/gl.tgz; }

lock-export:       ## 해시까지 고정한 requirements 내보내기(uv.lock 기준)
	$(UV) export --locked --no-dev --format requirements-txt --no-emit-project -q -o requirements.lock.txt
	$(UV) export --locked --format requirements-txt --no-emit-project -q -o requirements-dev.lock.txt

sbom: lock-export  ## CycloneDX 1.6 SBOM(docs/sbom.cdx.json)
	$(CYCLONEDX) requirements --of JSON --sv 1.6 -o docs/sbom.cdx.json requirements.lock.txt

security: lock-export ## 의존성 취약점, 정적 분석, 비밀값 검사, 보안 시험
	$(UV) lock --check
	$(PIP_AUDIT) -r requirements.lock.txt --require-hashes --disable-pip --progress-spinner off
	$(BANDIT) -q -r src/agent_core
	$(SEMGREP) scan --metrics=off --disable-version-check --error --quiet --config .semgrep $(SEMGREP_EXTRA) src/agent_core
	@test -x "$(GITLEAKS)" || $(MAKE) security-tools
	$(GITLEAKS) git --config .gitleaks.toml --redact --no-banner .
	$(GITLEAKS) dir --config .gitleaks.toml --redact --no-banner src tests docs domain
	$(UV) run --no-sync pytest -q -p no:cacheprovider tests/security
