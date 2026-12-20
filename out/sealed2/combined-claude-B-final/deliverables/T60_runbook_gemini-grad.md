# 키 교체 절차서: gemini-grad

- 발생: 2027-01-12 17:00
- 제공사: 구글, 프로젝트 grad-project, 끝 4자리 9E38, 지문 a0a73ea5d138
- 저장 위치: 내 컴퓨터(.env), GitHub Actions
- 판단: 경보 미조치 시간 초과, external_alert 원문의 형식이 불완전함(필수 칸 없음: opened_at), 원문 확인 필요
- 에이전트 요약: external_alert 원문의 형식이 불완전함(필수 칸 없음: opened_at), 원문 확인 필요. 근거: 형식 점검: 필수 칸 없음: opened_at. 키 폐기 승인을 요청합니다.

## 긴급 폐기 10단계(gemini-grad)

1. 키 식별: 지문 a0a73ea5d138, 끝 4자리 9E38, 처음 본 위치와 시각을 적는다. 원문은 적지 않는다.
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
