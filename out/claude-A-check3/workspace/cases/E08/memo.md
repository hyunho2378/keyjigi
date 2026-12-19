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

- 걸리는 원칙: **P-risk**. 아침 요약으로 미루는 것은 비공개 저장소 노출뿐이다. 이 사건은 공개 저장소(grad-project)에 살아 있는 운영 키가 노출됐고 공개 유출 기록도 있으므로, 지금 바로 알린다.
- 사용자 할 일:
  1. 키 폐기를 지금 승인한다. 외부 행동은 사람 승인 뒤에만 진행한다.
  2. 새 키를 발급해 앱에 교체해 넣고, grad-project 저장소의 커밋 이력에서 노출된 키를 지운다.
