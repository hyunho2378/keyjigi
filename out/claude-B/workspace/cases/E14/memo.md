# 사건 메모 E14

- 시각: 2026-12-16T15:00:00+09:00
- 사안: platform:vercel
- 판정: hold (platform_notice), 규칙 R12
- 설명: Vercel에 내 키 1개, 비용 이상 시 개입 근거로 씀
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- 제목: Vercel 보안 공지: 환경변수 교체 권고

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_profile
근거: 제목: Vercel 보안 공지: 환경변수 교체 권고
근거: 일부 프로젝트의 환경변수 접근 기록이 확인되었습니다. Vercel 환경변수에 저장한 비밀값을 교체해 주세요.
근거: label: '위험 성향 조심: 비공개 저장소 노출과 키 생존 시험 패턴도 바로 교체를 묻는다'

참고: 메타데이터의 `my_keys_there`에는 `gemini-prod`만 있습니다. 하지만 프로필 `key_locations`에서는 `anth-grad-prod`도 `vercel`에 있습니다. Vercel에 있는 내 키는 2개일 수 있으니 확인이 필요합니다.

## 결과물(drafter)

결과물 없음

## 다음 행동

## 다음 행동

걸리는 원칙: **P-budget**. 1시간에 10만 원이 넘을 때만 즉시 깨우고, 그 아래 증가는 아침 요약으로 받는다.

- 서연은 Vercel 환경변수에 `gemini-prod` 말고 `anth-grad-prod`도 들어 있는지 확인한다. 메타데이터에는 1개, 프로필에는 2개로 나와 서로 맞지 않는다.
- 판정은 hold로 둔다. 비용이 1시간에 10만 원을 넘으면 이 공지를 근거로 키 교체를 승인할지 정하고, 그 아래 증가는 아침 요약으로 본다.
