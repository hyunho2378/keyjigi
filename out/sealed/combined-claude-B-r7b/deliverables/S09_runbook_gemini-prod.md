# 키 교체 절차서: gemini-prod

- 발생: 2027-01-18 10:05
- 제공사: 구글, 프로젝트 hackathon-app, 끝 4자리 ZfcW, 지문 f5d3f79fccbc
- 저장 위치: Vercel, 내 컴퓨터(.env)
- 판단: 노출된 키가 살아 있음, 사용자의 조심 성향 원칙과 노출 위험도표상 공개 앱 번들에 살아 있는 내 키(gemini-prod)가 드러났으므로 즉시 폐기·교체 승인을 요청한다.
- 에이전트 요약: 구글 Play에 공개된 com.example.hackathon 0.9.2 앱의 assets/config.json에 구글 Gemini 키 gemini-prod(끝 ZfcW)가 들어 있고, 키는 아직 살아 있습니다. 앱을 내려받은 누구나 꺼내 쓸 수 있어 과제비로 나가는 한도(월 50만 원)까지 남이 쓸 수 있습니다. 키를 폐기하고 새 키로 교체하도록 승인해 주세요(배포된 앱의 Gemini 기능은 새 버전 전까지 끊깁니다).
순서: 1) 구글 콘솔에서 gemini-prod 키를 폐기하고 새 키를 발급한다 2) 새 키를 Vercel 환경 변수와 내 컴퓨터 .env에 넣는다 3) 앱 번들(assets/config.json)에서 키를 빼고 Gemini 호출을 Vercel 서버를 거치게 바꾼다 4) 수정한 앱 버전을 구글 Play에 올린다 5) 폐기 전후 Gemini 사용량에 처음 보는 호출이 있었는지 확인한다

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
