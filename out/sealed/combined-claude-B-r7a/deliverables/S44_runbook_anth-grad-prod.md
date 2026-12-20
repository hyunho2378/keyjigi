# 키 교체 절차서: anth-grad-prod

- 발생: 2027-01-31 14:00
- 제공사: 앤트로픽, 프로젝트 grad-project, 끝 4자리 FRAA, 지문 ce65903c6d35
- 저장 위치: Vercel, GitHub Actions
- 판단: 플랫폼 비밀값 노출 공지, GitHub 공지상 grad-project CI의 악성 패키지가 살아 있는 내 앤트로픽·Gemini 키를 공개 저장소로 유출했고 16시간째 미조치라, 조심 성향과 3시간 미조치 원칙에 따라 즉시 폐기를 묻는다.
- 에이전트 요약: 깃허브 공지에 따르면 1월 30일 22:14 grad-project CI가 악성 chart-utils-x 4.2.1을 설치했고, 이 실행에 들어간 앤트로픽 키 anth-grad-prod(끝 FRAA)와 Gemini 키 gemini-grad(끝 JnRS)가 공개 저장소로 유출됐습니다. 두 키 모두 아직 살아 있고 16시간째 조치가 없습니다. anth-grad-prod 폐기와 새 키 교체를 승인해 주시고, gemini-grad도 같이 바꾸는 걸 권합니다.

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
