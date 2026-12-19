# 사건 메모 E13

- 시각: 2026-12-15T10:00:00+09:00
- 사안: key:gemini-lab
- 판정: act (private_exposure), 규칙 R9
- 설명: 비공개 저장소 노출, 위험 성향 조심이라 계획 교체
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 저장소: lab-notes (비공개)
- 키 상태: 살아 있음

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_profile
근거: 저장소: lab-notes (비공개)
근거: 키 상태: 살아 있음
근거: label: '위험 성향 조심: 비공개 저장소 노출과 키 생존 시험 패턴도 바로 교체를 묻는다'

## 결과물(drafter)

- 계획 교체 9단계(gemini-lab) (deliverables/E13_runbook_gemini-lab.md)

## 다음 행동

## 다음 행동

- 적용 원칙: **P-risk**. 위험 성향이 '조심'이라 비공개 저장소 노출도 바로 교체를 묻는다.
- 서연은 비공개 저장소 lab-notes에 노출되어 아직 살아 있는 키의 교체를 승인한다. 승인 뒤에 새 키를 발급하고 기존 키를 폐기한다.
- 교체를 마치면 lab-notes에서 노출된 줄을 지운다. 지문과 끝 4자리로 폐기를 확인한다.
