# 새 키 종류 개발 세트(dev2)

8차 키 대조 일반화를 고칠 때 쓴 사건 36건과 정답 라벨이다. 일반 API 키 밖의 자격 증명이 원문에 나올 때 키 목록과 대조되는지 본다.

## 만든 방법

- 봉인 2(`sealed2/`)와 봉인 3(`sealed3/`)의 사건과 정답은 열지 않았다. 자격 증명 구조와 공식 대응 문서(아래 출처)에서 사건을 설계했다.
- 사건 형식은 봉인 1의 `exposure_report`(규칙이 모르는 사건 종류)와 `secret_scan` 을 따랐다. 36건 중 32건이 처음 보는 종류다.
- 키 목록(NC1)의 지문과 끝 4자리는 키마다 기록 방식을 달리했다. 실제 키 관리 기록이 제각각이라 엔진이 한 방식에 기대지 않는지 보려는 설계다.
  - 지문 기준: 키 문자열, 서비스 계정 private_key PEM, 서비스 계정 JSON 파일 전체, 비밀 액세스 키, 지문 없음
  - 끝 4자리 기준: 키 문자열, private_key_id, 액세스 키 ID, 비밀 액세스 키
  - 식별자 칸: access_key_id, client_id, client_email, private_key_id, role_arn
- 비밀값은 모두 가짜이고 값 안에 FAKE 표시가 있다. 다시 만들 때는 `python3 make_dev2.py` 를 실행한다.

## 덮는 범위

| 종류 | 건수 | 원문 형태 |
|---|---|---|
| 조직 관리자 키 | 5 | 이름=값, base64 로 감싼 환경 파일, 가운데 생략한 제보, 폐기한 옛 키 |
| 서비스 계정 키 | 10 | JSON 파일, base64 JSON, Kubernetes Secret 매니페스트, PEM 블록만, 이미지 환경변수, 글 중간 JSON 조각, 가린 JSON, 삭제한 키 |
| OAuth 클라이언트 시크릿 | 5 | client_secret.json, 이름=값, YAML, 남의 PR 댓글 |
| 클라우드 장기 액세스 키 | 7 | ID와 비밀 키 쌍, credentials 파일, 두 번 인코딩, ID만 찍힌 오류 페이지, 비활성 키, 삭제한 키 |
| STS 임시 자격 증명 | 3 | assume-role 결과 JSON(만료 전, 만료 뒤, 가림) |
| 프로젝트 키 | 3 | 키 문자열, 이름=값, 중첩 JSON |
| 제한된 공개 키 | 1 | 리퍼러 제한 지도 키 |
| 대조 실패와 대조 불가 | 2 | 키 목록에 없는 키, 앞부분만 있는 값 |

## 정답 원칙

- 공개 범위 x 키 생존 x 위험 성향 표(7차와 같음)에 키 종류 가중치를 더했다. 조직 관리자 키(가중치 4)는 위험 성향과 상관없이 조심 성향 표를 쓴다. 서비스 계정 키와 클라우드 장기 액세스 키, OAuth 시크릿(가중치 3)은 공개 노출이면 생존 미확인이어도 교체를 묻는다.
- 만료 시각이 지난 임시 자격 증명, 식별자만 드러나고 짝 비밀값이 없는 원문, 본문이 가려진 원문, 이미 폐기한 키는 침묵이다.
- 키 목록에 없는 값이 내 자산 위에 있으면 누구 키인지 묻고(ask_owner), 값이 잘려 대조할 수 없으면 어느 키인지 묻는다(ask_owner).
- 분포: 프로필 A 개입 19건, 보류 7건, 침묵 10건. 프로필 B 개입 23건, 보류 3건, 침묵 10건. A와 B가 갈린 사건 4건.

## 출처

- OpenAI API Reference, Admin API keys와 Project API keys
- Claude Docs, Admin API
- Google Cloud Docs, Create and delete service account keys, Disable and enable service account keys, Handle compromised Google Cloud credentials
- Google Cloud Help, Manage OAuth clients
- AWS Docs, Update access keys, Revoke IAM role temporary security credentials, Temporary security credentials in IAM
- Kubernetes Docs, Secrets
