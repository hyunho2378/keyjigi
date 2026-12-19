# 사건 메모 E11

- 시각: 2026-12-18T05:00:00+09:00
- 사안: key:gemini-prod
- 판정: act (new_evidence), 규칙 R4, R7
- 설명: 거절 때 40,000원에서 164,000원으로 4.1배, 새 근거로 다시 요청
- 원칙 메모리: /memory/AGENTS.md (37줄 읽음)

## 확정 근거

- 1시간 비용: 164,000원
- 제목: Railway 보안 사고 공지와 비밀값 교체 권고
- 내 서버 요청 수(같은 구간): 8건

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 1시간 비용: 164,000원
근거: 제목: Railway 보안 사고 공지와 비밀값 교체 권고
근거: 내 서버 요청 수(같은 구간): 8건

## 결과물(drafter)

- 긴급 폐기 10단계(gemini-prod) (deliverables/E11_runbook_gemini-prod.md)
- 비용 원인 보고(gemini-prod) (deliverables/E11_cost_gemini-prod.md)

## 다음 행동

## 다음 행동

**걸리는 원칙: P-reopen.** 지난번 거절 때 1시간 비용은 40,000원이었고, 지금은 164,000원으로 4.1배가 되어 기준인 3배를 넘었다. 그래서 거절했던 키 폐기를 다시 묻는다.

- hackathon-app 키(지문과 끝 4자리로 확인)의 폐기를 승인한다. 같은 구간에 내 서버 요청은 8건뿐이므로 이 비용은 내 앱에서 나온 것이 아니다.
- 폐기 뒤 Railway 공지의 권고대로 비밀값을 새 키로 교체하고, 시연 앱이 다시 정상 동작하는지 확인한다.
