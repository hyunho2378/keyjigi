# 사건 메모 E20

- 시각: 2026-12-19T04:00:00+09:00
- 사안: key:gemini-hack-dev
- 판정: act (key_probe), 규칙 R7
- 설명: 키 생존 시험 패턴, 위험 성향 조심이라 폐기 요청
- 원칙 메모리: /memory/AGENTS.md (35줄 읽음)

## 확정 근거

- 요청 수: 37건
- 1시간 비용: 30원
- 내 서버 요청 수(같은 구간): 0건

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_usage_history, get_schedule, get_profile
근거: 요청 수: 37건
근거: 내 서버 요청 수(같은 구간): 0건
근거: label: '위험 성향 조심: 비공개 저장소 노출과 키 생존 시험 패턴도 바로 교체를 묻는다'

## 결과물(drafter)

- 긴급 폐기 10단계(gemini-hack-dev) (deliverables/E20_runbook_gemini-hack-dev.md)

## 다음 행동

## 다음 행동

- 걸린 원칙: **P-risk**. 위험 성향이 조심이므로 키 생존 시험 패턴이 보이면 바로 교체를 묻는다.
- 같은 구간에 내 서버 요청은 0건인데 외부 요청이 37건 있었다. 서연은 해당 키의 폐기와 새 키 발급을 승인한다. 승인 전에는 키 폐기를 실행하지 않는다.
