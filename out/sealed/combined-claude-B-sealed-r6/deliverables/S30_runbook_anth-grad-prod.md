# 키 교체 절차서: anth-grad-prod

- 발생: 2027-01-26 10:00
- 제공사: 앤트로픽, 프로젝트 grad-project, 끝 4자리 FRAA, 지문 ce65903c6d35
- 저장 위치: Vercel, GitHub Actions
- 판단: 비공개 저장소 노출, 사용자 원칙 '위험 성향 조심: 비공개 저장소 노출과 키 생존 시험 패턴도 바로 교체를 묻는다'와 노출 위험도표(비공개 저장소, 조심이면 act)에 따라 살아 있는 내 키의 교체 승인을 요청한다.
- 에이전트 요약: 비공개 저장소 lab-notes의 .claude/settings.local.json 파일(커밋 71d0ce8 "작업 환경 백업")에 앤트로픽 키 anth-grad-prod(끝 4자리 FRAA)가 들어가 있고, 이 키는 아직 살아 있습니다. 공개 유출 기록과 이상 사용은 없지만(평소 1시간 800원), 비공개 저장소에 노출돼도 바로 교체한다는 원칙에 따라 키를 폐기하고 새 키로 바꾸는 것을 승인해 주세요. 새 키는 Vercel과 깃허브 Actions에 다시 넣어야 합니다.
순서: 1) 앤트로픽 콘솔에서 새 키를 발급한다 2) Vercel 환경변수의 키를 새 키로 바꾸고 재배포한다 3) 깃허브 Actions 시크릿을 새 키로 바꾼다 4) 기존 키(끝 FRAA)를 폐기한다 5) .claude/settings.local.json을 .gitignore에 추가하고 저장소 이력에서 키를 지운다

## 계획 교체 9단계(anth-grad-prod)

1. 키 식별과 사용처 목록 작성:
   - Vercel 프로젝트 Settings, Environment Variables에서 값을 바꾸고 재배포한다
   - GitHub 저장소 Settings, Secrets and variables, Actions에서 값을 바꾼다
2. 새 키 발급: console.anthropic.com의 API Keys에서 새 키를 만들고 워크스페이스 지출 한도를 건다.
3. 새 키를 대기 상태로 사용처에 넣는다.
4. 대표 사용처 1곳에서 새 키로 실제 호출이 되는지 확인한다.
5. 나머지 사용처를 바꾼다.
6. 옛 키 사용이 0건인지 하루 동안 본다.
7. 옛 키 폐기 승인 요청 뒤 폐기한다: 옛 키를 비활성화한 뒤 지운다(자동 비활성화 메일을 받았으면 다시 켜지 않는다).
8. 옛 키 거절과 새 키 성공을 함께 확인한다: 옛 키로 GET /v1/models 를 불러 401이 오는지 본다.
9. 장부에 교체일과 다음 교체 예정일(90일 뒤)을 적는다.

## 확인 항목

- 재배포 뒤 오류율이 평소 수준인지
- 옛 키로 들어온 요청이 0건인지

출처: Anthropic, API key best practices, GitHub Docs, Remediating a leaked secret
