# 키 교체 절차서: gemini-grad

- 발생: 2027-01-31 10:00
- 제공사: 구글, 프로젝트 grad-project, 끝 4자리 JnRS, 지문 02a6318b18b4
- 저장 위치: 내 컴퓨터(.env), GitHub Actions
- 판단: 노출된 키가 살아 있음, 내 키 gemini-grad가 공개 Actions 로그에 살아 있는 상태로 찍혔고, 사용자의 조심 위험 성향 원칙은 이보다 좁은 노출에도 바로 교체를 원하므로 지금 폐기 승인을 요청한다.
- 에이전트 요약: grad-project의 공개 Actions 실행 482번 로그('changed-files' 단계)에 Gemini 키 gemini-grad(끝 4자리 JnRS)가 base64로 두 번 감싼 형태로 찍혔고, 구글 기준으로 이 키는 아직 살아 있습니다. 서드파티 Action 태그가 바뀐 뒤에 생긴 일이라 누군가 일부러 빼냈을 수 있고, 공개 로그라서 누구든 디코딩해 과제비로 쓸 수 있습니다. 키를 폐기하고 새 키로 바꾼 뒤 깃허브 Actions 비밀값을 갱신하는 것을 승인해 주세요.
순서: 1) 구글 AI Studio/Cloud 콘솔에서 gemini-grad(끝 JnRS) 키를 폐기한다 2) 새 Gemini 키를 만들어 내 컴퓨터 .env와 깃허브 Actions 비밀값을 바꾼다 3) Actions 실행 482번 로그를 삭제한다 4) changed-files 서드파티 Action을 검증된 커밋 SHA로 고정한다 5) 폐기 전후 Gemini 사용량에 낯선 호출이 있는지 확인한다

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
