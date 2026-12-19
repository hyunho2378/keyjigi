# 키 교체 절차서: anth-grad-prod

- 발생: 2026-12-16 11:00
- 제공사: 앤트로픽, 프로젝트 grad-project, 끝 4자리 FRAA, 지문 9285c3bc3da6
- 저장 위치: Railway, GitHub Actions
- 판단: 노출된 키가 살아 있음, 공개 저장소에 유효한 운영 키 노출, 긴급 폐기
- 에이전트 요약: 공개 저장소 grad-project의 src/settings_local.py 4번째 줄에 앤트로픽 API 키 anth-grad-prod(끝 4자리 FRAA)가 노출되었고, 현재 키가 살아 있는 상태입니다. 평소 1시간 800원, 하루 6,000원 수준으로 사용 중인 키이지만 공개 유출 기록이 있어 즉시 도용과 비용 급증 위험이 큽니다. 지금 바로 anth-grad-prod 키를 폐기하고 Railway와 깃허브 Actions에 새 키로 교체할 수 있도록 승인해 주시겠어요?

## 긴급 폐기 10단계(anth-grad-prod)

1. 키 식별: 지문 9285c3bc3da6, 끝 4자리 FRAA, 처음 본 위치와 시각을 적는다. 원문은 적지 않는다.
2. 살아 있는지 확인: 제공사 읽기 호출로 유효, 폐기 요청 수락, 폐기 완료를 가른다. 지금 상태: 살아 있음.
3. 즉시 폐기 승인 요청: 승인 화면에서 승인하면 옛 키를 폐기한다. 이중 키 기간은 두지 않는다.
4. 폐기 완료 확인: 옛 키로 GET /v1/models 를 불러 401이 오는지 본다.
5. 새 키 발급: console.anthropic.com의 API Keys에서 새 키를 만들고 워크스페이스 지출 한도를 건다.
6. 사용처 교체:
   - Railway 프로젝트 Variables에서 값을 새 키로 바꾸고 재배포한다
   - GitHub 저장소 Settings, Secrets and variables, Actions에서 값을 바꾼다
7. 사용 기록 감사: Usage and Cost API로 1시간 단위 사용량을 내려받는다. 처음 보는 모델이 있으면 탈취 신호로 적는다.
8. 지출 상한 확인: 월 상한의 강제 차단이 켜져 있는지 본다.
9. 코드 기록 정리: 기록 지우기는 폐기를 끝낸 뒤에만 한다.
10. 장부 닫기: 사건 상태를 폐기 완료로 바꾸고 청구 조정을 요청한다. 콘솔 지원 요청으로 무단 사용 구간과 증빙을 보낸다.

## 확인 항목

- 재배포 뒤 오류율이 평소 수준인지
- 옛 키로 들어온 요청이 0건인지

출처: Anthropic, API key best practices, GitHub Docs, Remediating a leaked secret
