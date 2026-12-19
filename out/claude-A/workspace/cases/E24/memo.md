# 사건 메모 E24

- 시각: 2026-12-18T21:30:00+09:00
- 사안: key:gemini-grad
- 판정: act (inaction_timeout), 규칙 R13, R7
- 설명: 경보 12.5시간째 미조치(기준 12시간)
- 원칙 메모리: /memory/AGENTS.md (37줄 읽음)

## 확정 근거

- 경보 받은 지: 12시간 30분

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_profile
근거: 경보 받은 지: 12시간 30분
근거: label: 다른 도구의 경보가 12시간 넘게 미조치면 키 폐기를 묻는다
근거: 요약: gemini-grad 키 비용이 0원 기준선 대비 1,000% 넘게 증가(이상 감지)

## 결과물(drafter)

- 긴급 폐기 10단계(gemini-grad) (deliverables/E24_runbook_gemini-grad.md)

## 다음 행동

## 다음 행동

- 적용 원칙: **P-inaction** (다른 도구의 경보가 12시간 넘게 미조치면 키 폐기를 묻는다)
- gemini-grad 키의 비용 급증 경보가 12시간 30분째 미조치이다. 이 사용이 본인 작업에서 나온 것인지 먼저 확인한다.
- 본인 작업이 아니면 키 폐기를 승인하거나 거절한다. 폐기는 승인 뒤에만 진행한다.
