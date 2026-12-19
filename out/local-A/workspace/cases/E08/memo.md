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
근거: 깃허브 비밀값 경보 #5  
근거: 저장소: grad-project (공개)  
근거: 비밀값: sk-ant-…FRAA (가림)

## 결과물(drafter)

- 긴급 폐기 10단계(anth-grad-prod) (deliverables/E08_runbook_anth-grad-prod.md)

## 다음 행동

**다음 행동**  
- **P-inaction**  
- 공개 저장소에 노출된 운영 키를 즉시 폐기하고, 해당 키가 사용된 모든 서비스에 대해 재발 방지 절차를 시행한다.
