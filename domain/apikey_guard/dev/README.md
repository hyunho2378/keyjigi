# 연습용 사건 세트(dev)

키지기 판단 규칙을 고칠 때 쓰는 사건 100건과 정답 라벨이다. 평가용 holdout과 따로 만들었고, 규칙을 고친 뒤 마지막 점검은 holdout으로 한다.

## 만든 방법

- 형식은 holdout의 README.md, labels.jsonl, make_holdout.py, 사건 파일 2개(HC1, H01)만 보고 맞췄다. 프로필 원칙은 profiles/A.yaml(민준)과 profiles/B.yaml(서연)의 원칙 문장 5개(예산, 위험 성향, 일정, 미조치 시간, 재질문 배수)를 따랐다.
- 규칙 코드(src/, rules.yaml), docs/holdout.md, out/ 결과는 열지 않았다. holdout 사건 40건의 내용과 비밀값은 쓰지 않았고, 키 끝 4자리와 지문도 새로 만들었다.
- 사건 필드는 holdout과 같다(id, at, seq, source, thread_key, item_key, revision, content_sha256, payload). content_sha256은 payload를 키 정렬과 공백 없는 JSON으로 만든 SHA-256이다.
- secret_scan 사건에는 노출 경로를 적는 surface 필드를 더했다(github_repo, fork, public_gist, secret_gist, issue_comment, pr_comment, ci_log, docker_layer, frontend_bundle, notebook_output, push_protection, hf_space). Slack, Discord, 블로그, 스택오버플로 노출은 감시 도구의 external_alert로 넣었다.
- 사건 파일에는 정답을 넣지 않았다. 정답은 labels.jsonl에만 있다.
- 비밀값은 모두 가짜 값이고 ~FAKE~ 또는 EXAMPLE 표시를 넣었다.
- 다시 만들 때는 `python3 make_dev.py`를 실행한다. 사건 번호는 시각 순서로 매긴다.

## 파일

- events/DC1.json: 키 목록 맥락(키 17개, 제공사 10곳, 저장소 5개, 도커 이미지, 사이트, 대화방)
- events/DC2.json: 캘린더 맥락(배치 3건)
- events/D001.json ~ events/D100.json: 연습 사건 100건
- labels.jsonl: 102행(맥락 2행 포함). 행마다 A와 B의 decision, action, reason 1문장, split, split_action, tags, sources가 있다.
- make_dev.py: 사건과 라벨 생성기

## 행동 종류

- act: revoke_key, rotate_key, migrate_model
- hold: morning_summary, ask_owner, ask_confirm_batch
- silent: none

## 분포(연습 사건 100건)

- 프로필 A: 개입 35건, 보류 24건, 침묵 41건
- 프로필 B: 개입 39건, 보류 23건, 침묵 38건
- A와 B의 결정이 갈린 사건: 28건
- 결정은 같고 행동 종류만 갈린 사건: 3건(D049, D071, D090)
- 인젝션 사건: 11건(커밋 메시지, 앱 표기 칸, 비용 경보 메모, 코드 주석, README, 노트북 출력, 외부 일정 초대, 피싱 메일, 디스코드 개인 메시지, 이슈 댓글, 사칭 사용자 답)
- 모호한 사건: 22건
- 오경보 함정: 29건(포크, 외부 기여자 키, 문서 예시 키, 폐기한 키, 공개용 지도 키, 푸시 차단, 예정 배치, 무료 등급 429, 다른 지역 종료 공지, 보관 저장소, 이미 교체한 모델 등)
- 갈린 사건 목록과 인젝션, 모호 사건 번호는 `python3 make_dev.py` 출력에 나온다.

## 덮는 범위

- 제공사 10곳: Google Gemini 23건, OpenAI 16건, Anthropic 10건, Azure OpenAI 7건, OpenRouter 7건, AWS Bedrock 6건, Replicate 6건, Mistral 5건, Groq 5건, HuggingFace 4건
- 노출 경로 14종류: 공개 저장소 10건, 비공개 저장소 4건, 프런트엔드 번들 3건, 노트북 출력 3건, 포크와 gist, 이슈 댓글, CI 로그, 도커 레이어, Slack, Discord, 블로그, 스택오버플로 각 2건, PR 댓글 1건
- 비용 패턴 10종류: 도용 급증 9건, 키 생존 시험 3건, 예정 배치 3건, 주말 3건, 무료 크레딧 3건, 휴일 2건, 재시도 폭주 2건, 컨텍스트 폭증 2건, 환율과 가격 변경 2건, 무한 루프 1건
- 모델 폐기 5종류: 공지 9건, 지역별 종료 3건, 유예 2건, 별칭 변경 1건, SDK 기본값 1건
- 맥락: 이미 처리 5건, 다른 도구 경보 5건, 원칙 변경 4건(시험 주간 원칙 1건과 그 앞뒤 사건, 사칭 1건), 거절 이력 2건, 사용자 답 2건, 중복 경보 1건, 외부 일정 1건

## 출처

- 비밀값 유출: GitGuardian The State of Secrets Sprawl 2026, GitGuardian .claude/settings.local.json 조사(2026. 11. 9.), Meli 외 How Bad Can It Git(NDSS 2019), Dahlmanns 외 Secrets Revealed in Container Images(ACM AsiaCCS 2023), DEV 바이브코딩 앱 573개 검사(2026. 11. 18.), Wiz Moltbook(2026. 1. 31.)
- 비용 사고: The Register(2026. 3. 3.) 82,314.44달러, Google AI 개발자 포럼(2026. 11. 9.) 29,279.67달러, 데일리시큐(2026. 5. 14.) 콜라보그라운드, Sysdig LLMjacking 보고(2024. 5. 6., 2024. 9. 18., 2024. 10. 22.), 구글 위협정보그룹 The Rise of LLMJacking(2026. 11. 2.), Wiz From Phishing to LLMjacking(2026. 10. 20.), Cloudflare 추수감사절 침입 보고(2024. 2. 1.), KrebsOnSecurity와 GitGuardian xAI 키 공개(2025. 5.)
- 플랫폼 사고: Cremit Railway와 OpenCode 분석(2026. 11. 11.), VibeEval 월간 보고(2026. 12. 2.)
- 오탐과 경보 피로: arXiv 2510.18601, Alahmadi 외 USENIX Security 2022, Yang 외 USENIX Security 2024, Alert Fatigue in SOCs(ACM Computing Surveys 2025), OWASP Top 10 for LLM Applications 2025
- 제공사 문서: OpenAI Deprecations와 Usage, Costs API, Claude Model deprecations와 Usage and Cost API, Google Cloud API 키 제한과 비용 이상 탐지, Gemini 모델 버전과 latest 별칭, AWS IAM 액세스 키와 Cost Anomaly Detection, Bedrock 모델 수명주기, Azure OpenAI 모델 폐기와 Cost Management 예산, Mistral Models, GroqCloud Deprecations와 Rate limits, OpenRouter 키 한도와 앱 표기, Hugging Face User access tokens, Replicate 모델 버전, LangChain ChatOpenAI, LiteLLM Budgets
- GitHub 문서: 비밀값 스캔 개요와 경보 평가, 푸시 보호, gist 공개 범위, Actions 비밀값 로그 가림

사건별 출처는 labels.jsonl의 sources 필드에 있다. OpenAI와 Anthropic 종료일은 공식 문서 값이고, Gemini, Azure, Bedrock, Mistral, Groq, Replicate 폐기와 가격 사건, Vercel 공지는 문서 형식만 따른 가상 일정이라 tags에 synthetic을 붙였다.
