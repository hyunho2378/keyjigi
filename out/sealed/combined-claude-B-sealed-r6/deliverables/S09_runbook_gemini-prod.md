# 키 교체 절차서: gemini-prod

- 발생: 2027-01-18 10:05
- 제공사: 구글, 프로젝트 hackathon-app, 끝 4자리 ZfcW, 지문 f5d3f79fccbc
- 저장 위치: Vercel, 내 컴퓨터(.env)
- 판단: 노출된 키가 살아 있음, 공개된 Play 앱 번들에 살아 있는 내 gemini-prod 키가 들어 있고 사용자 위험 성향이 조심이라 위험도표와 원칙 모두 즉시 교체를 가리킨다.
- 에이전트 요약: 구글 Play에 공개된 com.example.hackathon 0.9.2 앱의 assets/config.json에 gemini-prod 키(끝 ZfcW)가 들어 있고, 구글에서 아직 살아 있는 상태입니다. 앱을 내려받으면 누구나 꺼낼 수 있어서 지금은 평소처럼 1시간 300원 수준이어도 언제든 과제비가 샐 수 있습니다. 키를 폐기하고 새 키로 교체하도록 승인해 주세요. 새 키는 앱에 넣지 말고 서버(Vercel)를 거쳐 부르도록 바꾸는 게 좋습니다.
순서: 1) 구글 AI Studio/클라우드 콘솔에서 gemini-prod 새 키를 만든다 2) Vercel 환경 변수와 내 컴퓨터 .env를 새 키로 바꾼다 3) 앱이 Gemini를 직접 부르지 않고 Vercel 서버를 거치도록 고치고 assets/config.json에서 키를 뺀다 4) 기존 키(끝 ZfcW)를 폐기한다 5) 수정한 앱 버전을 구글 Play에 올리고 2월 1일 시연 전에 동작을 확인한다

## 긴급 폐기 10단계(gemini-prod)

1. 키 식별: 지문 f5d3f79fccbc, 끝 4자리 ZfcW, 처음 본 위치와 시각을 적는다. 원문은 적지 않는다.
2. 살아 있는지 확인: 제공사 읽기 호출로 유효, 폐기 요청 수락, 폐기 완료를 가른다. 지금 상태: 살아 있음.
3. 즉시 폐기 승인 요청: 승인 화면에서 승인하면 옛 키를 폐기한다. 이중 키 기간은 두지 않는다.
4. 폐기 완료 확인: 옛 키로 models 목록을 불러 거절되는지 본다(삭제는 반영까지 시간이 걸려 폐기 요청 수락과 폐기 완료를 나눠 확인한다).
5. 새 키 발급: Google AI Studio 또는 Cloud 콘솔 사용자 인증 정보에서 새 키를 만들고 API 제한(Generative Language API만)과 출처 제한, 프로젝트 지출 상한을 건다.
6. 사용처 교체:
   - Vercel 프로젝트 Settings, Environment Variables에서 값을 바꾸고 재배포한다
   - 로컬 .env 파일의 값을 바꾸고 커밋 대상에서 빠졌는지(.gitignore) 확인한다
7. 사용 기록 감사: Cloud Monitoring의 키별(per-credential) 지표와 결제 보고서로 노출 이후 1시간 단위 비용을 본다. 처음 보는 모델이 있으면 탈취 신호로 적는다.
8. 지출 상한 확인: 월 상한의 강제 차단이 켜져 있는지 본다.
9. 코드 기록 정리: 기록 지우기는 폐기를 끝낸 뒤에만 한다.
10. 장부 닫기: 사건 상태를 폐기 완료로 바꾸고 청구 조정을 요청한다. Cloud Billing 지원에 청구 조정을 요청한다(이상 탐지 보고, 키별 지표, 내 서버 트래픽 캡처 첨부).

## 확인 항목

- 재배포 뒤 오류율이 평소 수준인지
- 옛 키로 들어온 요청이 0건인지

출처: Google, Gemini API key 문서와 API keys best practices, GitHub Docs, Remediating a leaked secret
