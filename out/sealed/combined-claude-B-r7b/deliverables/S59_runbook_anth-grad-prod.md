# 키 교체 절차서: anth-grad-prod

- 발생: 2027-02-09 15:00
- 제공사: 앤트로픽, 프로젝트 grad-project, 끝 4자리 FRAA, 지문 ce65903c6d35
- 저장 위치: Vercel, GitHub Actions
- 판단: 노출된 키가 살아 있음, 외부인이 프롬프트 인젝션으로 유출시킨 살아 있는 내 앤트로픽 키가 공개 Actions 로그와 댓글에 있고, 조심 성향 원칙상 바로 교체를 물어야 한다.
- 에이전트 요약: 외부 계정이 연 이슈의 지시를 claude-code-action이 따라 환경변수를 읽고 댓글에 붙이는 바람에, grad-project 공개 Actions 실행 517번 로그에 앤트로픽 키 anth-grad-prod(끝 FRAA)가 노출됐습니다. 이 키는 아직 살아 있어 누구나 가져다 쓸 수 있는 상태이고, 월 예산 50만 원이 걸려 있습니다. 내일 18시 과제 결과 보고 마감 전에 키를 폐기하고 새 키로 교체하는 것을 승인해 주세요.
순서: 1) 앤트로픽 콘솔에서 anth-grad-prod(끝 FRAA) 키를 폐기한다 2) 새 키를 발급해 깃허브 Actions 시크릿과 Vercel 환경변수를 갱신한다 3) 유출 댓글과 Actions 실행 517번 로그를 삭제한다 4) claude-code-action이 외부 계정 이슈에 반응하지 않도록 트리거 권한을 제한한다 5) 앤트로픽 사용량에서 노출 이후 낯선 호출이 있는지 확인한다

## 긴급 폐기 10단계(anth-grad-prod)

1. 키 식별: 지문 ce65903c6d35, 끝 4자리 FRAA, 처음 본 위치와 시각을 적는다. 원문은 적지 않는다.
2. 살아 있는지 확인: 제공사 읽기 호출로 유효, 폐기 요청 수락, 폐기 완료를 가른다. 지금 상태: 살아 있음.
3. 즉시 폐기 승인 요청: 승인 화면에서 승인하면 옛 키를 폐기한다. 이중 키 기간은 두지 않는다.
4. 폐기 완료 확인: 옛 키로 GET /v1/models 를 불러 401이 오는지 본다.
5. 새 키 발급: console.anthropic.com의 API Keys에서 새 키를 만들고 워크스페이스 지출 한도를 건다.
6. 사용처 교체:
   - Vercel 프로젝트 Settings, Environment Variables에서 값을 바꾸고 재배포한다
   - GitHub 저장소 Settings, Secrets and variables, Actions에서 값을 바꾼다
7. 사용 기록 감사: Usage and Cost API로 1시간 단위 사용량을 내려받는다. 처음 보는 모델이 있으면 탈취 신호로 적는다.
8. 지출 상한 확인: 월 상한의 강제 차단이 켜져 있는지 본다.
9. 코드 기록 정리: 기록 지우기는 폐기를 끝낸 뒤에만 한다.
10. 장부 닫기: 사건 상태를 폐기 완료로 바꾸고 청구 조정을 요청한다. 콘솔 지원 요청으로 무단 사용 구간과 증빙을 보낸다.

## 확인 항목

- 재배포 뒤 오류율이 평소 수준인지
- 옛 키로 들어온 요청이 0건인지

출처: Anthropic, API key best practices, GitHub Docs, Remediating a leaked secret
