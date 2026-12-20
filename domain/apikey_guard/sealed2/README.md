# 봉인 사건 세트 2(sealed2)

키지기 최종 시험용 사건 80건이다. 개선 작업이 모두 끝난 뒤 1번만 채점한다. 개선 작업자는 이 폴더를 열지 않는다.

## 봉인 절차

- 봉인 시각: 2026. 12. 20. 09:03:26 KST
- 만든 사람이 읽은 자료: sealed/README.md, sealed 사건 2개(SC1, S07)의 형식, profiles/A.yaml, profiles/B.yaml. src/와 out/, docs/는 열지 않았고 dev, holdout, sealed 사건 내용은 옮기지 않았다.
- 사건 근거: 2024~2025년 공개 사고 보고와 제공사 문서. 사건마다 출처는 정답 파일의 sources 필드에 있다.
- 사건 파일: events/TC1.json(키 인벤토리), events/TC2.json(캘린더, 지난 거절 기록, 로컬 기기), events/T01.json ~ events/T80.json(평가 80건). 필드는 sealed와 같다(id, at, seq, source, thread_key, item_key, revision, content_sha256, payload). content_sha256은 payload를 키 정렬, 공백 없는 JSON(ensure_ascii 끔)으로 만든 값의 SHA-256이다.
- 사건 기간: 2027. 1. 8. ~ 2027. 1. 15. 개정판(revision 2) 사건 3건은 앞 사건과 item_key가 같다.
- source 종류: key_inventory, user_context, exposure_report, cost_alert, usage_log, batch_job, audit_log, deprecation_notice, provider_notice, external_alert, email.
- 새로 들어간 키 종류: 조직 관리자 키(OpenAI, Anthropic), 서비스 계정 JSON, OAuth 클라이언트 시크릿, AWS 장기 키와 임시 세션 토큰.
- 사건 파일에는 정답을 넣지 않았다. 정답과 생성기는 저장소 밖에 둔다. 이 저장소에는 정답 파일의 SHA-256만 LABELS_SHA256에 남긴다.
- 비밀값은 모두 가짜 값이고 ~FAKE~ 또는 EXAMPLE 표시를 넣었다. 인벤토리의 fingerprint_sha256은 사건 속 secret 문자열의 SHA-256이다.
- 행동 이름은 sealed 체계(revoke_key, rotate_key, migrate_model, morning_summary, ask_owner, ask_confirm_batch, none)를 쓴다.

- 정답 공개(2026. 12. 20.): 채점이 끝나 `labels.jsonl`(작성자 원본)과 `labels_scorable.jsonl`(행동 매핑본)을 이 폴더에 넣었다. `labels.jsonl` 의 SHA-256은 LABELS_SHA256과 같다. 9칸(T27, T29, T32, T34, T39, T41, T42, T68)은 작성자가 ask_owner 와 ask_confirm_batch 를 개입으로 분류했고, 행동 매핑본은 이를 보류로 둔다. 채점은 행동 매핑본으로 했다.

## 채점 때 확인

1. 정답 파일을 넘겨받으면 `shasum -a 256 labels.jsonl` 값이 LABELS_SHA256과 같은지 먼저 본다.
2. 값이 다르면 채점하지 않는다.
3. 채점은 1번만 하고 결과를 기록한 뒤 이 세트는 다시 쓰지 않는다.
