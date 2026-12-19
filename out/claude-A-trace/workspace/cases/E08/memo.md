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
근거: 저장 위치: Railway, GitHub Actions

## 결과물(drafter)

- 긴급 폐기 10단계(anth-grad-prod) (deliverables/E08_runbook_anth-grad-prod.md)

## 다음 행동

## 다음 행동

- 걸리는 원칙은 **P-risk**다. 이 원칙은 비공개 저장소 노출만 아침 요약으로 미룬다. 이번 키는 공개 저장소 grad-project에 노출됐고 아직 살아 있으므로, 아침까지 기다리지 않고 지금 알린다.
- 민준은 키 폐기를 승인한 뒤 새 키를 발급해 Railway와 GitHub Actions의 저장값을 교체한다. 공개 저장소에서도 노출된 키를 지운다.
