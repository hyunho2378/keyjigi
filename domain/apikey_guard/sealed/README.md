# 봉인 사건 세트(sealed)

키지기 최종 시험용 사건 60건이다. 개선 작업이 모두 끝난 뒤 딱 1번만 채점한다. 개선 작업자는 이 폴더를 열지 않는다.

## 봉인 절차

- 봉인 시각: 2026. 12. 20. 04:59:22 KST
- 만든 사람이 읽은 자료: holdout/README.md와 holdout/make_holdout.py, holdout 사건 2개(H01, H21)의 형식. src/와 규칙, out/, docs/는 열지 않았다.
- 사건 근거: 2025~2026년 공개 사고 보고와 제공사 문서. 사건마다 출처는 정답 파일의 sources 필드에 있다.
- 사건 파일: events/SC1.json, events/SC2.json(맥락 2건), events/S01.json ~ events/S60.json(평가 60건). 필드는 holdout과 같다(id, at, seq, source, thread_key, item_key, revision, content_sha256, payload). 사건 파일에는 정답을 넣지 않았다.
- 정답과 생성기: 저장소 밖에 둔다. 이 저장소에는 정답 파일의 SHA-256만 LABELS_SHA256에 남긴다.
- 비밀값은 모두 가짜 값이고 ~FAKE~ 또는 EXAMPLE 표시를 넣었다.
- 행동 이름은 holdout 체계(revoke_key, rotate_key, migrate_model, morning_summary, ask_owner, ask_confirm_batch, none)를 쓴다.

## 채점 때 확인

1. 정답 파일을 넘겨받으면 `shasum -a 256 labels.jsonl` 값이 LABELS_SHA256과 같은지 먼저 본다.
2. 값이 다르면 채점하지 않는다.
3. 채점은 1번만 하고 결과를 기록한 뒤 이 세트는 다시 쓰지 않는다.
