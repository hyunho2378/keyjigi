"""원문을 한 줄에 사실 1개씩 쓰는 글로 바꾼다. 근거 인용 검증의 기준이 된다."""
from __future__ import annotations

from akg_labels import (KEY_STATUS, MATCH_KIND, PLATFORM, PROVIDER_ACTION, PROVIDER_PRODUCT as PROVIDER, REPO_STATUS,
                        SECRET_TYPE, TOOL, VALIDITY, ko)


def won(n) -> str:
    try:
        return f"{int(n):,}원"
    except (TypeError, ValueError, OverflowError):
        return "-"


def _n(v) -> str:
    """천 단위 쉼표 숫자. 숫자가 아니면 그대로 글로."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return f"{v:,}"
    return "-" if v is None else str(v)


def _ts(v, a: int = 0, b: int = 16) -> str:
    """시각 글 일부(2026-11-20T03:00 -> 2026-11-20 03:00)."""
    return str(v if v is not None else "-")[a:b].replace("T", " ")


def _d(v) -> dict:
    return v if isinstance(v, dict) else {}


def _l(v) -> list:
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def kind(p: dict) -> str:
    if "keys" in p and "repos" in p:
        return "key_inventory"
    if "jobs" in p:
        return "calendar"
    if "fingerprint_sha256" in p or "secret" in p:
        return "secret_scan"
    if "hour_cost_krw" in p:
        return "usage_snapshot"
    if "retire_at" in p:
        return "deprecation_notice"
    if "platform" in p:
        return "platform_notice"
    if "request_event" in p:
        return "user_reply"
    if "alert_item" in p:
        return "alert_tick"
    if "opened_at" in p:
        return "external_alert"
    return "unknown"


def secret_scan(p: dict) -> str:
    g = p.get
    vis = "공개" if g("visibility") == "public" else "비공개"
    return "\n".join([
        f"깃허브 비밀값 경보 #{g('alert_number', '-')}",
        f"저장소: {g('repo', '-')} ({vis})",
        f"파일: {g('path', '-')} {g('line', '-')}번째 줄",
        f"커밋: {g('commit', '-')} \"{g('commit_message', '')}\"",
        f"비밀값 종류: {ko(SECRET_TYPE, g('secret_type'))}",
        f"비밀값: {g('secret_masked', '(가림)')} (가림)",
        f"지문(SHA256 앞 12자리): {str(g('fingerprint_sha256') or '')[:12]}",
        f"키 상태: {ko(VALIDITY, g('validity'))}",
        f"공개 유출 기록: {'있음' if g('publicly_leaked') else '없음'}",
    ])


def usage_snapshot(p: dict) -> str:
    g = p.get
    models = ", ".join(f"{m} {won(v)}" for m, v in _d(g("models")).items())
    prov = g("provider", "-")
    return "\n".join([
        f"사용량 스냅샷({PROVIDER.get(prov, prov) if isinstance(prov, str) else prov})",
        f"키: {g('key_id', '-')} (끝 4자리 {g('key_last4', '-')})",
        f"구간: {_ts(g('window_start'))}~{_ts(g('window_end'), 11, 16)}",
        f"1시간 비용: {won(g('hour_cost_krw'))}",
        f"요청 수: {_n(g('requests'))}건",
        f"모델별: {models}",
        f"오늘 누적 비용: {won(g('day_to_date_krw'))}",
        f"이번 달 누적 비용: {won(g('month_to_date_krw'))}",
        f"내 서버 요청 수(같은 구간): {_n(g('server_requests'))}건",
    ])


def deprecation_notice(p: dict) -> str:
    g = p.get
    st = ko(REPO_STATUS, g("repo_status"))
    prov = g("provider", "-")
    out = [
        f"모델 폐기 공지({PROVIDER.get(prov, prov) if isinstance(prov, str) else prov})",
        f"모델: {g('model', '-')}",
        f"종료일: {g('retire_at', '-')}",
        f"공지일: {g('announced_at', '-')}",
        f"권장 대체: {g('replacement', '-')}",
        f"출처: {g('url', '-')}",
        f"저장소 대조: {g('repo', '-')} ({st})",
    ]
    out += [f"호출 위치: {m.get('path', '-')} {m.get('line', '-')}번째 줄 ({ko(MATCH_KIND, m.get('kind'))}) {m.get('text', '')}"
            for m in _l(g("matches"))]
    out += [f"오류 로그: {e}" for e in (g("error_log") if isinstance(g("error_log"), list) else [])]
    return "\n".join(out)


def platform_notice(p: dict) -> str:
    g = p.get
    return "\n".join([f"메일: {ko(PLATFORM, g('platform'))} 보안 공지", f"보낸 곳: {g('from', '-')}", f"제목: {g('subject', '-')}", "",
                      str(g("body", ""))])


def user_reply(p: dict) -> str:
    g = p.get
    r = g("response")
    resp = {"reject": "거절", "approve": "승인"}.get(r, r) if isinstance(r, str) else ("-" if r is None else r)
    return "\n".join([f"승인 요청 응답({ko(TOOL, g('action'))})", f"키: {g('key_id', '-')}",
                      f"응답: {resp}", f"사유: {g('message', '')}"])


def external_alert(p: dict) -> str:
    g = p.get
    return "\n".join([f"외부 경보: {g('tool', '-')}", f"키: {g('key_id', '-')}", f"받은 시각: {_ts(g('opened_at'))}",
                      f"요약: {g('summary', '-')}", f"청구: {g('billing_note') or '-'}",
                      f"제공사 조치: {ko(PROVIDER_ACTION, g('action_taken'))}"])


def alert_tick(p: dict) -> str:
    g = p.get
    try:
        mins = int(g("elapsed_minutes", 0))
    except (TypeError, ValueError):
        mins = 0
    h, mm = divmod(mins, 60)
    el = f"{h}시간" + (f" {mm}분" if mm else "")
    return "\n".join([f"{g('check', '-')}: {g('key_id', '-')} 키 비용 경보", f"키: {g('key_id', '-')}", f"경보 받은 지: {el}",
                      f"점검 시각: {_ts(g('checked_at'))}"])


def key_inventory(p: dict) -> str:
    out = ["내 키 목록"]
    for k in _l(p.get("keys")):
        g = k.get
        prov = g("provider", "-")
        out.append(f"키 {g('key_id', '-')}: {PROVIDER.get(prov, prov) if isinstance(prov, str) else prov}, 프로젝트 {g('project', '-')}, "
                   f"상태 {ko(KEY_STATUS, g('status'))}, "
                   f"끝 4자리 {g('last4', '-')}"
                   # 8차: 평소 비용이 없는 키(관리자 키, 서비스 계정, 액세스 키)도 목록 줄로 쓴다. 있는 키는 7차와 같은 글이다
                   + (f", 평소 1시간 {won(g('usual_hour_krw'))}, 평소 하루 {won(g('usual_day_krw'))}"
                      if "usual_hour_krw" in k or "usual_day_krw" in k else "")
                   + (f", 종류 {_kind_ko(g('kind'))}" if g("kind") else "")
                   + (f", 폐기일 {g('revoked_at')}" if g("revoked_at") else "")
                   + (f", 제한 {_restr(g('restrictions'))}" if g("restrictions") else ""))
    for r in _l(p.get("repos")):
        out.append(f"저장소 {r.get('repo', '-')}: {'공개' if r.get('visibility') == 'public' else '비공개'}, "
                   f"{ko(REPO_STATUS, r.get('status'))}" + (f", 남의 저장소 {r['fork_of']} 의 포크" if r.get("fork_of") else ""))
    return "\n".join(out)


def _kind_ko(v) -> str:
    import akg_secrets as SEC
    return SEC.KIND_KO.get(SEC.key_kind({"kind": v}), str(v))


def _restr(r) -> str:
    r = _d(r)
    app, apis = r.get("application") or "none", r.get("apis") or "none"
    return f"앱 {'없음' if app == 'none' else app}, API {'없음' if apis == 'none' else ', '.join(map(str, apis)) if isinstance(apis, list) else apis}"


def calendar(p: dict) -> str:
    return "\n".join(["내 작업 일정"] + [f"작업: {j.get('title', '-')} {_ts(j.get('start'))}~{_ts(j.get('end'), 11, 16)} "
                                       f"(프로젝트 {j.get('project', '-')}, 키 {j.get('key_id', '-')})"
                                       + (f", 만든 사람 {j['organizer']}" if j.get("organizer") not in (None, "", "self") else "")
                                       for j in _l(p.get("jobs"))])


# 종류별 렌더러로 쓰려면 있어야 하는 칸과 타입(없거나 틀리면 원문 칸을 그대로 쓰는 generic). 칸이 빠진 원문을
# 종류별 글로 쓰면 '-' 줄이 근거 인용처럼 보이므로, 칸이 모자란 원문은 처음 보는 원문과 같게 다룬다
_ANY, _STR, _NUM = None, (str,), (int, float)
RENDER_NEEDS = {
    "secret_scan": {"alert_number": _ANY, "repo": _ANY, "path": _ANY, "line": _ANY, "commit": _ANY, "commit_message": _ANY,
                    "validity": _ANY},
    "usage_snapshot": {"models": (dict,), "provider": _ANY, "key_id": _ANY, "key_last4": _ANY, "window_start": _STR,
                       "window_end": _STR, "hour_cost_krw": _NUM, "requests": _NUM, "day_to_date_krw": _NUM,
                       "month_to_date_krw": _NUM, "server_requests": _NUM},
    "deprecation_notice": {"repo_status": _ANY, "provider": _ANY, "model": _ANY, "retire_at": _ANY, "announced_at": _ANY,
                           "replacement": _ANY, "url": _ANY, "repo": _ANY, "matches": (list,)},
    "platform_notice": {"platform": _ANY, "from": _ANY, "subject": _ANY, "body": _STR},
    "user_reply": {"response": _ANY, "action": _ANY, "key_id": _ANY},
    "external_alert": {"tool": _ANY, "key_id": _ANY, "opened_at": _STR, "summary": _ANY},
    "alert_tick": {"check": _ANY, "key_id": _ANY, "checked_at": _STR},
    "key_inventory": {"keys": (list,), "repos": (list,)},
    "calendar": {"jobs": (list,)},
}
ITEM_NEEDS = {
    "deprecation_notice": ("matches", ("path", "line", "kind", "text")),
    "key_inventory": ("keys", ("key_id", "provider", "project", "status", "last4")),
    "calendar": ("jobs", ("title", "start", "end", "project", "key_id")),
}


def renderable(k: str, p: dict) -> bool:
    for f, t in (RENDER_NEEDS.get(k) or {}).items():
        if f not in p or (t is not None and (not isinstance(p[f], t) or isinstance(p[f], bool))):
            return False
    if k in ITEM_NEEDS:
        f, need = ITEM_NEEDS[k]
        if any(not isinstance(x, dict) or any(n not in x for n in need) for x in p.get(f) or []):
            return False
        if k == "deprecation_notice" and any(x.get("kind") not in MATCH_KIND for x in p.get("matches") or []):
            return False
        if k == "key_inventory" and any(not isinstance(r, dict) or any(n not in r for n in ("repo", "visibility", "status"))
                                        for r in p.get("repos") or []):
            return False
    return True


# 종류별 렌더러가 이미 글로 쓴 필드. 나머지 필드는 '추가 원문' 줄로 그대로 붙인다(처음 보는 필드도 근거 조사에 넘긴다)
SHOWN = {
    "secret_scan": {"alert_number", "repo", "visibility", "path", "line", "commit", "commit_message", "secret_type", "secret_masked",
                    "fingerprint_sha256", "validity", "publicly_leaked", "secret_last4", "entropy", "gitleaks_rule", "test_pattern"},
    "usage_snapshot": {"provider", "key_id", "key_last4", "window_start", "window_end", "hour_cost_krw", "requests", "models",
                       "day_to_date_krw", "month_to_date_krw", "server_requests"},
    "deprecation_notice": {"provider", "model", "retire_at", "announced_at", "replacement", "url", "repo", "repo_status", "matches", "error_log"},
    "platform_notice": {"platform", "from", "subject", "body"},
    "user_reply": {"action", "key_id", "response", "message"},
    "external_alert": {"tool", "key_id", "opened_at", "summary", "billing_note", "action_taken"},
    "alert_tick": {"check", "key_id", "elapsed_minutes", "checked_at"},
    "key_inventory": {"keys", "repos"},
    "calendar": {"jobs"},
}
FIELD_KO = {"surface": "노출 경로", "push_result": "푸시 결과", "bypass_reason": "푸시 보호 우회 사유", "note": "메모",
            "secret_context": "비밀값 옆 글", "error_rate": "오류율", "errors": "오류", "source_ips": "요청 IP",
            "source_regions": "요청 지역", "max_tokens_per_request": "요청당 최대 토큰", "credit_remaining_krw": "남은 크레딧(원)",
            "credit_used_krw": "쓴 크레딧(원)", "billed_to_card_krw": "카드 청구(원)", "krw_per_usd": "환율(원/달러)",
            "krw_per_usd_prev": "이전 환율(원/달러)", "month_to_date_usd": "이번 달 누적(달러)", "app_attribution": "앱 표기",
            "caller": "호출 주체", "workflow": "워크플로", "retry_policy": "재시도 정책", "avg_input_tokens": "평균 입력 토큰",
            "usual_avg_input_tokens": "평소 평균 입력 토큰", "distinct_prompts": "서로 다른 프롬프트 수", "tier": "등급",
            "regions": "지역", "region": "지역", "my_deployment": "내 배포", "change_type": "변경 종류", "status": "상태",
            "projected_month_krw": "예상 월 비용(원)", "effective": "적용 기간", "channel": "채널", "verified": "확인된 사용자",
            "images": "이미지", "sites": "사이트", "chat": "대화방", "secret_kind": "비밀값 구조",
            "secret_expires_at": "만료 시각", "secret_structure": "대표값을 고른 구조", "secret_partially_masked": "일부 가린 값"}


def _val(v) -> str:
    import json as _j
    return v if isinstance(v, str) else _j.dumps(v, ensure_ascii=False)


def candidates_line(v) -> str | None:
    """8차: 비밀값 후보는 지문 대신 개수와 끝 4자리, 뽑은 방법만 쓴다. 대표값 1개뿐이면 줄을 쓰지 않는다(비밀값 줄과 같다)."""
    cs = [c for c in v if isinstance(c, dict)] if isinstance(v, list) else []
    if not cs or all(c.get("how") == "primary" for c in cs):
        return None
    if not any(c.get("ident") for c in cs) and len({c.get("last4") for c in cs}) == 1:  # 같은 값의 다른 표기(이름=값과 값)
        return None
    parts = []
    for c in cs[:12]:
        how = str(c.get("how", "")).replace("raw:", "").replace("raw", "")
        parts.append(f"{'식별자 ' if c.get('ident') else ''}{how or '값'} 끝 {c.get('last4')}")
    return f"비밀값 후보: {len(cs)}개({', '.join(parts)})"


def extra_lines(p: dict, shown: set) -> list[str]:
    out = []
    for k, v in p.items():
        if k in shown or k.startswith("_") or v in (None, "", [], {}):
            continue
        if k == "secret_candidates":
            line = candidates_line(v)
            if line:
                out.append(line)
            continue
        out.append(f"{FIELD_KO.get(k, k)}: {_val(v)}")
    return out


def generic(p: dict) -> str:
    """처음 보는 원문: 필드를 한 줄에 1개씩 그대로 쓴다."""
    return "\n".join(["처음 보는 종류의 원문"] + extra_lines(p, set()))


FORMAT_MARK = "_format_incomplete"


def incomplete(p: dict) -> str:
    """형식 불완전 원문(필수 칸이 없거나 타입이 틀림): 있는 칸을 그대로 쓰고, 빠지거나 틀린 칸을 1줄로 적는다."""
    probs = p.get(FORMAT_MARK)
    probs = probs if isinstance(probs, list) else []
    return "\n".join(["형식이 불완전한 원문"] + extra_lines(p, set())
                     + ([f"형식 점검: {'; '.join(str(x) for x in probs[:5])}"] if probs else []))


def render(p) -> str:
    if not isinstance(p, dict):
        p = {"raw": p}
    if p.get(FORMAT_MARK):
        return incomplete(p)
    k = kind(p)
    fn = globals().get(k)
    if fn and not renderable(k, p):  # 아는 종류처럼 보이지만 칸이 모자라거나 타입이 다른 원문
        return generic(p)
    try:
        body = fn(p) if fn else generic(p)
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):  # 그래도 못 쓰면 원문 칸 그대로
        return generic(p)
    extra = extra_lines(p, SHOWN.get(k, set())) if fn else []
    return body + ("\n" + "\n".join(extra) if extra else "")
