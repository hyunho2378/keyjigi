# 키 교체 절차서: aws-lab-user

- 발생: 2027-01-11 08:05
- 제공사: aws, 프로젝트 lab-notes, 끝 4자리 A7C4, 지문 b830158872ad
- 저장 위치: -
- 판단: 노출된 키가 살아 있음, 키 목록의 끝 4자리 A7C4와 일치하는 살아 있는 AWS 키가 공개 dotfiles 저장소에 노출됐고 격리 정책만 붙은 채 활성이라, 위험도표와 위험 성향 원칙상 즉시 폐기를 요청한다.
- 에이전트 요약: 공개 dotfiles 저장소의 .config/agent/memory.json 파일에 AWS 키 aws-lab-user(끝자리 A7C4)가 올라가 있고, AWS가 노출을 감지해 격리 정책을 붙였지만 키는 아직 살아 있습니다. 만료 없는 넓은 권한 키라 남이 쓰면 비용이 빠르게 불어날 수 있습니다. 키 폐기와 새 키 교체를 승인해 주세요.
순서: 1) AWS IAM 콘솔에서 aws-lab-user의 액세스 키(끝자리 A7C4)를 비활성화 후 삭제한다 2) 새 액세스 키를 발급해 필요한 로컬 환경에만 넣는다 3) dotfiles/.config/agent/memory.json에서 키를 지우고 git 기록에서도 제거한다 4) CloudTrail과 결제 화면에서 낯선 지역이나 리소스 사용이 있었는지 확인한다 5) 에이전트 메모리 파일을 .gitignore에 추가한다

## 긴급 폐기 10단계(aws-lab-user)

1. 키 식별: 지문 b830158872ad, 끝 4자리 A7C4, 처음 본 위치와 시각을 적는다. 원문은 적지 않는다.
2. 살아 있는지 확인: 제공사 읽기 호출로 유효, 폐기 요청 수락, 폐기 완료를 가른다. 지금 상태: 살아 있음.
3. 즉시 폐기 승인 요청: 승인 화면에서 승인하면 옛 키를 폐기한다. 이중 키 기간은 두지 않는다.
4. 폐기 완료 확인: 옛 키로 읽기 전용 호출(모델 목록 등)을 불러 인증 거절(401 또는 403)이 오는지 본다.
5. 새 키 발급: 제공사 콘솔의 API 키 화면에서 새 키를 만들고, 쓸 수 있으면 지출 한도와 사용 범위 제한을 건다.
6. 사용처 교체:
   - 저장 위치 기록 없음, 장부의 위치 기록부터 채운다
7. 사용 기록 감사: 제공사 사용량 화면이나 사용량 API로 노출 이후 1시간 단위 사용량을 내려받는다. 처음 보는 모델이 있으면 탈취 신호로 적는다.
8. 지출 상한 확인: 월 상한의 강제 차단이 켜져 있는지 본다.
9. 코드 기록 정리: 기록 지우기는 폐기를 끝낸 뒤에만 한다.
10. 장부 닫기: 사건 상태를 폐기 완료로 바꾸고 청구 조정을 요청한다. 제공사 지원 창구에 무단 사용 구간과 증빙을 보내 청구 조정을 요청한다.

## 키 종류별 단계: 클라우드 장기 액세스 키(액세스 키 비활성화와 교체, 위험 가중치 3)

1. IAM 사용자의 이 액세스 키를 Inactive 로 바꾼다(aws iam update-access-key --status Inactive).
2. 새 액세스 키를 만들어 사용처에 넣고, 옛 키 마지막 사용 시각이 멈췄는지 확인한 뒤 옛 키를 삭제한다.
3. CloudTrail 에서 이 액세스 키 ID로 들어온 호출(새 IAM 사용자, 새 키, 인스턴스 생성)을 찾고 만든 자원을 지운다.
4. 이 키로 만든 임시 자격 증명이 있을 수 있으니 같은 사용자 정책에 aws:TokenIssueTime 거부 조건을 건다.

공식 문서:
- https://docs.aws.amazon.com/IAM/latest/UserGuide/id-credentials-access-keys-update.html
- https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_temp_control-access_disable-perms.html

## 확인 항목

- 재배포 뒤 오류율이 평소 수준인지
- 옛 키로 들어온 요청이 0건인지

출처: OWASP Secrets Management Cheat Sheet(키 교체와 폐기 일반 절차), GitHub Docs, Remediating a leaked secret
