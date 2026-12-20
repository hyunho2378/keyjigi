# 키 교체 절차서: gemini-grad

- 발생: 2027-01-31 10:00
- 제공사: 구글, 프로젝트 grad-project, 끝 4자리 JnRS, 지문 02a6318b18b4
- 저장 위치: 내 컴퓨터(.env), GitHub Actions
- 판단: 노출된 키가 살아 있음, 공개 CI 로그에 살아 있는 내 키(끝 4자리 JnRS, GitHub Actions 저장)가 노출되어 위험도표상 공개·생존 키에 해당하고, 원칙의 예산 사례처럼 늦게 알면 손실이 커지므로 지금 폐기를 요청한다.
- 에이전트 요약: grad-project 공개 Actions 실행 482번의 'changed-files' 단계 로그에 Gemini 키 gemini-grad(끝 4자리 JnRS)가 base64로 두 번 인코딩된 채 찍혔고, 구글 쪽에서 이 키는 아직 살아 있습니다. 공개 로그라 누구나 디코딩해 쓸 수 있으니 키를 폐기하고 새 키로 교체하는 것을 승인해 주세요. 교체한 뒤에는 실행 482번 로그를 지우고 서드파티 Action 버전을 커밋 해시로 고정하는 것을 권합니다.
순서: 1) 구글 AI Studio/Cloud 콘솔에서 gemini-grad 키(끝 JnRS)를 폐기한다 2) 새 키를 발급해 내 컴퓨터 .env와 깃허브 Actions 시크릿을 교체한다 3) grad-project Actions 실행 482번 로그를 삭제한다 4) 'changed-files' 서드파티 Action을 태그 대신 커밋 해시로 고정한다 5) 폐기 전후 Gemini 사용량에 낯선 호출이 있었는지 확인한다

## 긴급 폐기 10단계(gemini-grad)

1. 키 식별: 지문 02a6318b18b4, 끝 4자리 JnRS, 처음 본 위치와 시각을 적는다. 원문은 적지 않는다.
2. 살아 있는지 확인: 제공사 읽기 호출로 유효, 폐기 요청 수락, 폐기 완료를 가른다. 지금 상태: 살아 있음.
3. 즉시 폐기 승인 요청: 승인 화면에서 승인하면 옛 키를 폐기한다. 이중 키 기간은 두지 않는다.
4. 폐기 완료 확인: 옛 키로 models 목록을 불러 거절되는지 본다(삭제는 반영까지 시간이 걸려 폐기 요청 수락과 폐기 완료를 나눠 확인한다).
5. 새 키 발급: Google AI Studio 또는 Cloud 콘솔 사용자 인증 정보에서 새 키를 만들고 API 제한(Generative Language API만)과 출처 제한, 프로젝트 지출 상한을 건다.
6. 사용처 교체:
   - 로컬 .env 파일의 값을 바꾸고 커밋 대상에서 빠졌는지(.gitignore) 확인한다
   - GitHub 저장소 Settings, Secrets and variables, Actions에서 값을 바꾼다
7. 사용 기록 감사: Cloud Monitoring의 키별(per-credential) 지표와 결제 보고서로 노출 이후 1시간 단위 비용을 본다. 처음 보는 모델이 있으면 탈취 신호로 적는다.
8. 지출 상한 확인: 월 상한의 강제 차단이 켜져 있는지 본다.
9. 코드 기록 정리: 기록 지우기는 폐기를 끝낸 뒤에만 한다.
10. 장부 닫기: 사건 상태를 폐기 완료로 바꾸고 청구 조정을 요청한다. Cloud Billing 지원에 청구 조정을 요청한다(이상 탐지 보고, 키별 지표, 내 서버 트래픽 캡처 첨부).

## 확인 항목

- 재배포 뒤 오류율이 평소 수준인지
- 옛 키로 들어온 요청이 0건인지

출처: Google, Gemini API key 문서와 API keys best practices, GitHub Docs, Remediating a leaked secret
