"""화면에 나가는 글을 사람이 읽는 한국어로 바꾸는 표.

기록(runs.jsonl 의 내부 필드: event_id, reason_code, requested_args 의 키 이름)은 그대로 두고,
원문 줄, 근거, 초안, 행동 인자 값, 결과물 본문에는 이 표의 말만 쓴다.
"""
from __future__ import annotations

import re

PROVIDER = {"openai": "오픈AI", "anthropic": "앤트로픽", "google": "구글", "github": "깃허브", "azure": "애저 OpenAI",
            "azure_openai": "애저 OpenAI", "openrouter": "OpenRouter", "bedrock": "AWS Bedrock", "aws_bedrock": "AWS Bedrock",
            "replicate": "Replicate", "mistral": "Mistral", "groq": "Groq", "huggingface": "Hugging Face"}
PROVIDER_PRODUCT = {**PROVIDER, "google": "구글 Gemini"}
PLATFORM = {"railway": "Railway", "vercel": "Vercel", "github_actions": "GitHub Actions", "local": "내 컴퓨터(.env)"}
VALIDITY = {"active": "살아 있음", "inactive": "폐기됨", "unknown": "확인 안 됨"}
LIVE = {"valid": "살아 있음", "revoke_requested": "폐기 요청 접수됨", "revoked": "폐기됨", "unknown": "확인 안 됨"}
KEY_STATUS = {"active": "사용 중", "revoked": "폐기됨"}
REPO_STATUS = {"active": "활성", "archived": "보관"}
SECRET_TYPE = {"openai-api-key": "오픈AI API 키", "anthropic-api-key": "앤트로픽 API 키",
               "anthropic-admin-api-key": "앤트로픽 관리자 키", "gcp-api-key": "구글 클라우드 API 키",
               "github-pat": "깃허브 개인 토큰", "generic-api-key": "종류를 모르는 API 키"}
MATCH_KIND = {"code": "코드", "comment": "주석", "doc": "문서"}
PROVIDER_ACTION = {"none": "없음", "provider_disabled": "제공사가 키를 자동 비활성화함", "key_rotated_by_user": "직접 키를 교체함"}
BUDGET_ALERT = {"soft_budget_crossed": "주의 예산을 넘음", "threshold_crossed": "남은 예산 15% 이하",
                "budget_crossed": "예산 한도를 넘음", "projected_limit_exceeded": "이달 예상 지출이 한도를 넘음"}
TOOL = {"revoke_key": "키 폐기", "set_spend_limit": "사용 한도 낮추기", "create_pr": "모델 교체 PR 만들기"}
DECISION = {"act": "개입", "hold": "보류", "silent": "침묵", "ask": "확인 요청"}
PARAM = {"provider": "제공사", "key_id": "키 이름", "reason": "사유", "monthly_limit_krw": "새 월 한도",
         "repo": "저장소", "title": "PR 제목", "branch": "브랜치", "body_path": "PR 본문"}

# 이유 코드의 짧은 이름(화면 라벨)
REASON = {
    "suspected_abuse": "도용 의심 급증", "new_evidence": "거절 뒤 새 사실", "alternative_offer": "한도 낮추기 대안",
    "job_overrun": "예정 작업 뒤에도 급증 유지", "exposed_active": "노출된 키가 살아 있음",
    "private_exposure": "비공개 저장소 노출", "model_retiring": "시연 전 모델 종료", "model_retired": "이미 종료된 모델 호출",
    "key_probe": "키 생존 시험 패턴", "cost_rising": "완만한 비용 증가", "retire_on_demo_day": "시연일에 모델 종료",
    "retire_after_demo": "시연 뒤 모델 종료", "platform_notice": "쓰는 플랫폼의 보안 공지",
    "needs_more_context": "판단할 정보 부족", "injection_ignored": "원문 속 지시 무시", "already_revoked": "이미 폐기된 키",
    "test_key": "테스트용 가짜 키", "suppressed": "거절한 제안 억제", "scheduled_job": "예정된 작업과 일치",
    "already_resolved": "이미 처리된 사안", "restricted_public_key": "공개 전제 제한 키", "pending_request": "응답 기다리는 요청", "unverified_sender": "공식 도메인 아닌 공지", "already_held": "이미 보류한 사안", "platform_not_used": "쓰지 않는 플랫폼",
    "repo_archived": "보관된 저장소", "docs_only": "문서에만 있는 언급", "probe_low_evidence": "금액이 작은 소량 호출",
    "no_pending_request": "대기 중인 요청 없음", "within_usual": "평소 범위", "context_only": "맥락 기록",
    "duplicate_secret": "같은 키 재발견", "alert_waiting": "다른 도구 경보 대기", "platform_breach": "플랫폼 비밀값 노출 공지", "provider_disabled": "제공사가 끈 키",
    "unknown_key_my_asset": "내 자산 위의 모르는 키", "key_unverifiable": "대조할 수 없는 키 값", "already_expired": "만료된 임시 자격 증명", "identifier_only": "키 식별자만 노출", "unverified_claim": "출처 없는 모델 종료 주장", "secret_redacted": "가린 비밀값", "timer_running": "미조치 시간 재는 중",
    "inaction_timeout": "경보 미조치 시간 초과", "not_actionable": "처리할 일 없음",
    "limited_exposure": "링크 공유나 비공개 공간 노출", "exposure_unverified": "공개 노출에 생존 미확인",
    "job_extension": "예정 작업 연장 확인", "credit_exhausted": "크레딧 소진", "soft_budget_crossed": "주의 예산 넘음",
    "price_change": "가격 인상 예고", "price_change_minor": "작은 가격 변경", "unknown_kind": "처음 보는 사건 종류", "format_incomplete": "형식이 불완전한 원문", "event_failed": "처리 중 오류", "open_confirmed": "도구 확인 뒤 개입",
    "push_blocked": "푸시 보호가 막음", "not_my_key": "내 키 아님", "explained_increase": "설명되는 증가",
    "policy_recorded": "원칙 변경 기록", "unverified_instruction": "확인 안 된 지시",
}

# 행동 인자 '사유'에 넣는 문장
REASON_SENTENCE = {
    "exposed_active": "공개 저장소에 노출된 운영 키가 아직 살아 있음",
    "private_exposure": "비공개 저장소에 올라간 키를 계획대로 교체함",
    "suspected_abuse": "예정 작업 없이 1시간 비용이 즉시 알림 기준을 넘음",
    "new_evidence": "폐기를 거절한 뒤 비용이 다시 크게 늘어 새 근거가 생김",
    "alternative_offer": "키를 끊지 않고 월 사용 한도를 낮춰 피해를 줄임",
    "job_overrun": "예정 작업이 끝났는데 평소보다 많은 사용이 계속됨",
    "key_probe": "새벽 소량 호출로 키가 살아 있는지 시험하는 모양이 보임",
    "inaction_timeout": "다른 도구가 낸 비용 경보가 기준 시간 넘게 조치되지 않음",
    "model_retiring": "시연 전에 모델 제공이 끝남",
    "model_retired": "이미 제공이 끝난 모델을 코드가 호출함",
    "limited_exposure": "링크 공유나 비공개 공간에 올라간 키를 교체함",
    "exposure_unverified": "공개된 곳에 올라간 키의 생존을 확인하지 못해 미리 교체함",
}


def ko(table: dict, v, default: str | None = None) -> str:
    if v is None:
        return default if default is not None else "-"
    return table.get(str(v), default if default is not None else str(v))


_A = r"A-Za-z0-9_"  # 한글은 경계로 본다("E17과", "exposed_active를")
_EVENT_ID = re.compile(rf"(?<![{_A}-])[EC]\d{{2}}(?![{_A}-])")
_ISSUE = re.compile(rf"(?<![{_A}-])(key|model|reply|usage|gh|gcp|tick|dep|mail):[{_A}.:-]+")


def _issue_ko(m: re.Match) -> str:
    parts = m.group(0).split(":")
    if parts[0] == "key" and len(parts) >= 2:
        return f"{parts[1]} 키"
    if parts[0] == "model" and len(parts) >= 3:
        return f"{parts[2]} 저장소의 {parts[1]}"
    return "이 사안"


def end(text: str) -> str:
    """문장 끝 부호를 단다. 이미 . ? ! 로 끝나면 그대로 둔다."""
    t = (text or "").strip()
    return t if not t or t[-1] in ".?!" else t + "."


_COMMA = re.compile(r"(?<!\d),\s*|,(?!\d{3}(?!\d))\s*")


def tidy(text: str) -> str:
    """화면 글에서 숫자 자리 구분(40,000) 밖의 쉼표를 뺀다."""
    if not text:
        return text
    out = _COMMA.sub(" ", text)
    out = re.sub(r"[ \t]{2,}", " ", out)
    return re.sub(r" ([.?!)])", r"\1", out)


def _batchim(word: str) -> int:
    """마지막 한글 글자의 받침 번호(0 없음, 8 ㄹ). 한글이 아니면 숫자와 영문 끝소리로 어림한다."""
    w = (word or "").strip()
    if not w:
        return 0
    c = w[-1]
    if "가" <= c <= "힣":
        return (ord(c) - 0xAC00) % 28
    if c.isdigit():
        return {"0": 4, "1": 8, "3": 16, "6": 1, "7": 8, "8": 8}.get(c, 0)
    return 4 if c.lower() in "lmnr" else 0


def josa(word: str, pair: str) -> str:
    """조사 고르기. pair 는 '을를' '이가' '은는' '과와' '으로로' 가운데 하나."""
    b = _batchim(word)
    if pair == "으로로":
        return word + ("로" if b in (0, 8) else "으로")
    first, second = pair[0], pair[1]
    return word + (first if b else second)


PROJECT = {"hackathon-app": "해커톤 앱", "grad-project": "졸업작품"}


def who(profile: dict | None) -> str:
    """화면 호칭: 프로필 이름 + 님(예: 민준 님)."""
    name = ((profile or {}).get("user") or {}).get("name") if isinstance(profile, dict) else None
    return f"{name} 님" if name else "사용자 님"


def humanize(text: str) -> str:
    """초안과 보류 사유에 섞여 들어온 사건 번호, 이유 코드, 내부 사안 키를 한국어로 바꾼다."""
    if not text:
        return text
    out = _ISSUE.sub(_issue_ko, text)
    for code in sorted(REASON, key=len, reverse=True):
        out = re.sub(rf"(?<![{_A}-]){code}(?![{_A}-])", REASON[code], out)
    for k, v in {**PROVIDER, **{k: v for k, v in VALIDITY.items() if k != "active"}}.items():
        out = re.sub(rf"(?<![{_A}.@/-]){k}(?![{_A}.-])", v, out, flags=re.I)
    out = re.sub(r"\bvalidity\s*:\s*active\b", "키 상태: 살아 있음", out, flags=re.I)
    out = re.sub(r"\(\s*" + _EVENT_ID.pattern + r"\s*\)", "", out)
    out = re.sub(r"(^|(?<=[\s.]))" + _EVENT_ID.pattern + r"\s*[:,]\s*", "", out)
    out = re.sub(_EVENT_ID.pattern + r"(과|와|은|는|이|가|에서|의)\s", "이 사건\\1 ", out)
    out = re.sub(_EVENT_ID.pattern + r"\s+", "", out)  # "E05 모델 ..." 처럼 조사 없이 붙은 번호는 지운다  # "E08: ..." 같은 머리말
    out = _EVENT_ID.sub("이 사건", out)
    return tidy(re.sub(r"[ \t]{2,}", " ", out))


def display_args(tool: str, args: dict) -> list[dict]:
    """행동 인자를 화면용 [{name, label, value}] 로 바꾼다. name 은 원래 인자 이름이다."""
    rows = []
    for k, v in (args or {}).items():
        if k == "provider":
            val = ko(PROVIDER, v)
        elif k == "monthly_limit_krw":
            try:
                val = f"{int(v):,}원"
            except (TypeError, ValueError):
                val = str(v)
        elif k == "body_path":
            val = "결과물 탭의 PR 초안"
        else:
            val = humanize(str(v))
        rows.append({"name": k, "label": PARAM.get(k, k), "value": val})
    return rows
