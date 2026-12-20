"""키지기 보안 계층.

| 모듈 | 맡는 일 |
|---|---|
| vault | 비밀값 보관(macOS 키체인, 없으면 0600 파일). 키는 이름표로만 부른다 |
| liveness | 사용자가 등록한 자기 키의 생존 3상태 검증과 폐기 뒤 2단계 재검증 |
| egress | 커넥터 아웃바운드 SSRF 차단(https, 허용 호스트, 공인 IP 고정 연결, 리다이렉트 재검사) |
| http_guard | 로컬 API 방어(Host, Origin, 크기, 속도, 보안 헤더, 토큰 회전, 웹훅 서명과 nonce, 응답 DLP) |
| llm_guard | 외부 원문 격리, 인젝션 신호, LLM 출력 비밀값 재검사 |
| policy | LLM 이 낸 행동의 스키마와 허용 목록 검사(실행 직전 한 번 더) |
| envaudit | 환경변수와 비밀 파일 권한 점검, 자식 프로세스 환경 정리 |
| detect | 엔트로피와 가짜 값 거르기(gitleaks, detect-secrets 방식) |
| state | 보안 상태 저장소(security.sqlite): 검증 기록, 폐기 추적, nonce |
| secret_rules | gitleaks 규칙의 Go 정규식을 파이썬으로 옮기기, gitleaks 와 같은 엔트로피와 허용 목록 거르기(정밀 모드) |
| output_guard | 결과물(절차서, PR 초안) 이름과 경로 검사, 심볼릭 링크 제거, 키 원문과 위험 명령, 허용 밖 링크 지우기 |
| logsafe | 감사 로그와 콘솔 로그에 들어가는 외부 글의 줄바꿈, ANSI 제어열, 양방향 제어 글자 지우기 |
"""
