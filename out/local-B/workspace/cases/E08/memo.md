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
근거: 파일: src/settings_local.py 4번째 줄  
근거: 비밀값 종류: 앤트로픽 API 키

## 결과물(drafter)

- 긴급 폐기 10단계(anth-grad-prod) (deliverables/E08_runbook_anth-grad-prod.md)

## 다음 행동

다음 행동  
P-risk: 비공개 저장소 노출과 키 생존 시험 패턴을 바로 교체를 묻는다.  
사용자는 즉시 해당 API 키를 폐기하고, 폐기 사실을 기록한 뒤, 새로운 키를 발급받아 src/settings_local.py 에 반영한다.
