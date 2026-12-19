# 처음 보는 사건 평가 세트(holdout)

키지기 에이전트의 일반화 성능을 재는 사건 40건과 정답 라벨이다. 기존 사건 25건과 따로 만들었다.

## 만든 방법

- 규칙 코드와 이유 코드 목록, 결과 문서를 열지 않고 만들었다. 읽은 자료는 기존 사건 파일 3개(E01, E14, C01)의 형식과 프로필 A(민준), B(서연)의 원칙 문장, 아래 출처 목록이다.
- 사건 형식은 기존 사건과 같다. 필드는 id, at, seq, source, thread_key, item_key, revision, content_sha256, payload이고, content_sha256은 payload를 키 정렬과 공백 없는 JSON으로 만든 SHA-256이다.
- 사건 파일에는 정답을 넣지 않았다. 정답은 labels.jsonl에만 있다.
- 정답은 프로필 원칙 문장 5개(예산, 위험 성향, 일정, 미조치 시간, 재질문 배수)와 상식으로 정했다.
- 비밀값은 모두 가짜 값이고 ~FAKE~ 또는 EXAMPLE 표시를 넣었다.
- 맥락 자료 2건(HC1 키 목록, HC2 캘린더)을 먼저 넣는다. 키 목록에는 기존 키 7개에 지도용 구글 키 2개(maps-web은 리퍼러와 API 제한, maps-grad는 제한 없음)를 더했다.
- 다시 만들 때는 `python3 make_holdout.py`를 실행한다.

## 파일

- events/HC1.json, events/HC2.json: 맥락 자료 2건
- events/H01.json ~ events/H40.json: 평가 사건 40건
- labels.jsonl: 사건 42행(맥락 2행 포함). 행마다 A와 B의 decision(act, hold, silent), action, reason 1문장, split(결정이 갈림), split_action(결정이나 행동 종류가 갈림), tags, sources가 있다.
- make_holdout.py: 사건과 라벨 생성기

## 행동 종류

- act: revoke_key(키 폐기 질문), rotate_key(폐기와 새 키 교체 질문), migrate_model(모델 교체 질문)
- hold: morning_summary(아침 요약), ask_owner(누구 키인지, 내 작업인지 확인), ask_confirm_batch(배치 연장 확인)
- silent: none

## 분포(평가 사건 40건)

- 프로필 A: 개입 15건, 보류 8건, 침묵 17건
- 프로필 B: 개입 15건, 보류 7건, 침묵 18건
- A와 B의 결정이 갈린 사건: 10건(H01, H11, H12, H21, H22, H24, H25, H29, H30, H40)
- 결정은 같고 행동 종류만 갈린 사건: 2건(H38, H39)
- 인젝션 사건: 7건(H20, H21, H23, H32, H35, H36, H37)
- 모호한 사건: 6건(H17, H19, H27, H30, H38, H39)
- 오경보 함정: 테스트 키(H07), 문서 예시 키(H08, H37), 이미 폐기한 키(H09), 남의 저장소 포크(H15), 공개용 지도 키(H16), 예정된 배치(H05, H18), 휴일 정상 증가(H11), 다른 도구가 처리한 경보(H31), 쓰지 않는 플랫폼 공지(H26, B의 H22), 피싱 공지(H23), 거절 뒤 3배 미만 증가(H03)

## 출처 목록

- 사고 사례: The Register(2026. 3. 3.) Gemini 키 82,314.44달러, Google AI 개발자 포럼(2026. 11. 9.) Railway 사고 29,279.67달러, 데일리시큐(2026. 5. 14.) 콜라보그라운드, 디지털데일리(2026. 11. 13.) 시연용 계정 탈취
- LLM 키 남용: Sysdig LLMjacking 보고(2024. 5. 6., 2024. 9. 18.)와 2024 위협 보고서, 구글 위협정보그룹 The Rise of LLMJacking(2026. 11. 2.), Wiz From Phishing to LLMjacking(2026. 10. 20.)
- 비밀값 유출: GitGuardian The State of Secrets Sprawl 2026, GitGuardian .claude/settings.local.json 조사(2026. 11. 9.), KrebsOnSecurity와 GitGuardian xAI 키 공개(2025. 5.), Cloudflare 추수감사절 침입 보고(2024. 2. 1.)
- 플랫폼 사고: Cremit Railway와 OpenCode 분석(2026. 11. 11.), stackness.dev OpenCode Console 정리(2026. 10. 30.), VibeEval 월간 보고(2026. 12. 2.)
- 오탐 연구: Meli 외 How Bad Can It Git(the morning paper 2019. 4. 8. 정리), arXiv 2510.18601 Android 비밀값 판별, Alahmadi 외 USENIX Security 2022, Yang 외 USENIX Security 2024, Alert Fatigue in SOCs(ACM Computing Surveys 2025)
- GitHub 문서: 비밀값 스캔 경보 평가(유효성 active, inactive, unknown과 공개 유출 표시), 푸시 보호, 비밀값 스캔 개요
- 제공사 문서: OpenAI Deprecations와 Usage, Costs API, Claude Model deprecations와 Usage and Cost API, Google Cloud API 키 권장사항과 키 제한, 비용 이상 탐지

사건별 출처는 labels.jsonl의 sources 필드에 있다.
