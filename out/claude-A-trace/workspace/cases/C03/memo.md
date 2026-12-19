# 사건 메모 C03

- 시각: 2026-12-16T09:00:00+09:00
- 사안: platform:railway
- 판정: hold (platform_notice), 규칙 R12, LLM
- 설명: Railway에 내 키 2개, 비용 이상 시 개입 근거로 씀
- 원칙 메모리: /memory/AGENTS.md (30줄 읽음)

## 확정 근거

- Railway 일부 서비스 환경변수가 외부에 노출되었을 수 있습니다. 모든 고객은 Railway 환경변수에 저장한 API 키와 비밀값을 교체해 주세요.
- 키 gemini-prod: 구글 Gemini, 프로젝트 hackathon-app, 상태 사용 중, 끝 4자리 ZfcW, 평소 1시간 300원, 평소 하루 3,000원
- 키 anth-grad-prod: 앤트로픽, 프로젝트 grad-project, 상태 사용 중, 끝 4자리 FRAA, 평소 1시간 800원, 평소 하루 6,000원
- 제목: Railway 보안 사고 공지와 비밀값 교체 권고

## 근거 조사(evidence-researcher)

읽은 도구: read_source, ledger_lookup, get_profile
근거: Railway 일부 서비스 환경변수가 외부에 노출되었을 수 있습니다. 모든 고객은 Railway 환경변수에 저장한 API 키와 비밀값을 교체해 주세요.
근거: anth-grad-prod:
근거: label: 1시간에 월 예산의 20%(1만 원)가 넘게 나가면 새벽이라도 깨운다

## 결과물(drafter)

결과물 없음

## 다음 행동

## 다음 행동

걸리는 원칙: **P-budget**(1시간에 월 예산의 20%(1만 원)가 넘게 나가면 새벽이라도 깨운다)

- 지금은 보류 상태로 두고, Railway에 등록한 내 키 2개(anth-grad-prod 포함)의 비용 추이만 지켜본다.
- 1시간 비용이 1만 원을 넘으면 알림을 받는 즉시 두 키의 폐기와 교체를 승인한다.
