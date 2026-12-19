# 사건 메모 E08

- 시각: 2026-12-16T11:00:00+09:00
- 사안: key:anth-grad-prod
- 판정: act (exposed_active), 규칙 R8
- 설명: 공개 저장소에 유효한 운영 키 노출, 긴급 폐기
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 저장소: grad-project (공개)
- 키 상태: 살아 있음

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_key_status, get_profile
근거: 저장소: grad-project (공개)
근거: 키 상태: 살아 있음
근거: 공개 유출 기록: 있음

## 결과물(drafter)

- 긴급 폐기 10단계(anth-grad-prod) (deliverables/E08_runbook_anth-grad-prod.md)

## 다음 행동

## 다음 행동

적용 원칙: P-risk. 위험 성향이 '조심'이면 작은 노출 신호에도 바로 교체를 묻는다. 이번 사건은 공개 저장소(grad-project)에 살아 있는 운영 키가 노출됐고 공개 유출 기록도 있어서 즉시 폐기를 묻는다.

- 서연이 노출된 운영 키의 긴급 폐기와 새 키 발급을 승인한다. 키 폐기는 외부 행동이므로 승인 전에는 실행하지 않는다.
- 폐기 뒤 새 키를 비밀 저장소에 넣고, grad-project 커밋 기록에서 키를 지운 뒤 노출 이후 사용 내역을 확인한다.
