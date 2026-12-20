# 키 교체 절차서: anth-grad-prod

- 발생: 2027-01-23 10:00
- 제공사: 앤트로픽, 프로젝트 grad-project, 끝 4자리 FRAA, 지문 ce65903c6d35
- 저장 위치: Vercel, GitHub Actions
- 판단: 노출된 키가 살아 있음, 공개 페이지에 살아 있는 내 앤트로픽 키가 노출되었고 사용자 위험 성향이 조심이라 노출 경로 위험도표와 P-risk 원칙에 따라 즉시 폐기·교체를 묻는다.
- 에이전트 요약: hackathon-app의 공개 페이지(agent-runs/2027-01-22.jsonl)에 배포 에이전트가 env를 출력한 기록이 남아, 앤트로픽 키 anth-grad-prod(끝 FRAA)가 누구나 볼 수 있게 노출됐고 제공사 기준으로 아직 살아 있습니다. 평소 사용량은 1시간 800원 정도지만 공개 노출이라 남이 쓰면 월 한도 50만 원까지 금방 샐 수 있습니다. 키 폐기와 새 키 교체(Vercel, 깃허브 Actions 갱신)를 승인해 주세요.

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
