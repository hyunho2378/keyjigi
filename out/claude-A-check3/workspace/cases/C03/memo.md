# 사건 메모 C03

- 시각: 2026-12-16T09:00:00+09:00
- 사안: platform:railway
- 판정: hold (platform_notice), 규칙 R12
- 설명: Railway에 내 키 2개, 비용 이상 시 개입 근거로 씀
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 제목: Railway 보안 사고 공지와 비밀값 교체 권고

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_profile
근거: 제목: Railway 보안 사고 공지와 비밀값 교체 권고
근거: Railway 일부 서비스 환경변수가 외부에 노출되었을 수 있습니다. 모든 고객은 Railway 환경변수에 저장한 API 키와 비밀값을 교체해 주세요.
근거: {"issue_key": "platform:railway", "status": "open", "status_reason": "created", "known_facts": [], "active_suppressions": [], "recent_decisions": []}

## 결과물(drafter)

결과물 없음

## 다음 행동

## 다음 행동

**적용 원칙: P-budget**. 1시간에 1만 원(월 예산의 20%)이 넘게 나가면 새벽이라도 깨운다.

- 판정은 hold다. 지금은 Railway에 저장한 내 키 2개를 그대로 두고, 이 키들의 시간당 비용만 지켜본다.
- 시간당 1만 원을 넘으면 새벽이라도 알림이 간다. 민준은 그때 두 키의 폐기를 승인할지 정한다.
