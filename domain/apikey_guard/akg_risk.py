"""노출 경로 위험도표와 비용 정량화, 판정 상세(위험 신호, 원칙 대조, 반대 근거, 예상 손실, 확신도).

사건 번호나 사건 내용을 보지 않는다. 노출 경로의 공개 범위, 키 생존, 노출 시간, 사용자 원칙(예산, 위험 성향, 일정, 미조치 시간)만 쓴다.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

import akg_labels as L

# 노출 경로 -> 공개 범위(public: 누구나 검색이나 목록으로 볼 수 있음, link: 주소를 아는 사람, group: 정해진 사람들,
# private: 나와 협업자, blocked: 저장되지 않음). 근거: GitHub gist 공개 범위 문서, GitHub 푸시 보호 문서,
# Meli 외 How Bad Can It Git(NDSS 2019: 공개 커밋 키는 평균 20초 안에 수집 시작)
SURFACE_SCOPE = {
    "github_repo": None,          # 저장소 공개 여부를 따른다
    "fork": "public", "public_gist": "public", "issue_comment": "public", "pr_comment": "public",
    "ci_log": None, "docker_layer": None, "frontend_bundle": None, "notebook_output": None, "hf_space": "public",
    "secret_gist": "link", "push_protection": None,
    "stackoverflow": "public", "blog": "public", "discord_public": "public",
    "link_shared": "link", "private_chat": "group", "direct_message": "group",
}
VISIBILITY_SCOPE = {"public": "public", "unlisted": "link", "protected": "group", "internal": "group", "private": "private",
                    "app_users": "group"}  # 7차: 내 앱 사용자만 보는 곳(공개 챗봇의 시스템 프롬프트 등)은 정해진 사람들
# 7차: 공지의 플랫폼 이름 -> 키를 둔 곳 이름(프로필 key_locations, 키 목록 deployments 의 이름)
PLATFORM_ALIAS = {"github": "github_actions"}
# 남이 올린 글이나 남의 커밋이 따라온 경로: 내 키 목록에 없으면 내 일이 아니다
THIRD_PARTY_SURFACES = {"fork", "pr_comment", "issue_comment", "stackoverflow", "blog"}
RISK_KO = {"normal": "보통", "cautious": "조심"}
SCOPE_KO = {"public": "누구나 볼 수 있는 공개 공간", "link": "주소를 아는 사람만 보는 링크 공유", "group": "정해진 사람만 보는 비공개 공간",
            "private": "비공개 저장소", "blocked": "푸시 보호에 막혀 저장되지 않은 커밋"}

# 외부 경보 요약 글에서 노출 경로를 읽는 단서(경보 도구마다 필드가 없어서 글로 온다)
_SURFACE_HINTS = [
    (("스택오버플로", "stack overflow", "stackoverflow"), "stackoverflow"),
    (("블로그", "blog"), "blog"),
    (("공개 gist", "공개 Gist", "public gist"), "public_gist"),
    (("링크가 있는", "링크 공유", "anyone with the link"), "link_shared"),
    (("개인 메시지", "다이렉트 메시지", "개인 DM"), "direct_message"),
    (("디스코드", "discord", "Discord"), "discord_public"),
    (("비공개 채널", "private channel", "Slack", "슬랙", "#"), "private_chat"),
    (("공개 저장소", "public repo"), "github_repo"),
]
_EXPOSURE_WORDS = ("발견", "포함", "붙여넣", "노출", "문자열", "게시", "토큰", "유출")
_COST_WORDS = ("비용", "기준선", "예산", "청구", "호출 기록", "사용량", "접근 권한")
PLACEHOLDER = re.compile(r"EXAMPLE|replace[-_]?me|your[_-]?api[_-]?key|xxxx|dummy|sk-test", re.I)


def infer_surface(text: str) -> str | None:
    low = text.lower()
    for words, s in _SURFACE_HINTS:
        if any(w.lower() in low for w in words):
            return s
    return None


_NOTIFIED_WORDS = ("알림", "메일", "통보", "notified", "emailed")


# ---------- 7차: 제공사 조치, 플랫폼 공지, 출처 없는 주장 ----------

def provider_disabled(action_taken: str) -> bool:
    """경보의 조치 기록이 제공사가 키를 끈 것인지(사용자가 교체나 폐기를 한 것이 아님)."""
    t = (action_taken or "").lower()
    return "provider" in t and "user" not in t


# 공지가 비밀값을 밖으로 드러냈거나 빼돌렸다고 알리는 말. 또는 교체 요구가 내 값을 덮는 범위(모두, 기준일 이전)로 온 경우.
# 범위 없는 '일부 프로젝트 접근 기록'과 교체 권고만으로는 내 값이 든다는 근거가 없어 보류(이후 비용 이상의 근거)로 둔다
_BREACH_WORDS = ("외부", "노출", "열렸", "훔쳐", "탈취", "유출", "악성", "exposed", "compromised", "exfiltrat")
_ROTATE_WORDS = ("교체해 주세요", "교체하세요", "교체해야", "교체가 필요", "rotate")
_COVER_WORDS = ("모두", "전부", "all of")
_SECRET_NAME = re.compile(r"(?<![A-Za-z0-9_])([A-Z][A-Z0-9]*)_(?:API_)?KEY(?![A-Za-z0-9_])")
_PROVIDER_OF_NAME = {"GEMINI": "google", "GOOGLE": "google", "OPENAI": "openai", "ANTHROPIC": "anthropic", "CLAUDE": "anthropic"}
_BEFORE_DATE = re.compile(r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})\.\s*이전")


def breach_notice(text: str) -> bool:
    """공지가 비밀값이 밖으로 드러났거나 빼돌려졌다고 알리거나, 기준일로 범위를 정해 교체를 요구하는지."""
    t = text or ""
    secret = "비밀값" in t or "키" in t or "환경변수" in t
    exposed = any(w in t for w in _BREACH_WORDS) and secret
    dated = any(w in t for w in _ROTATE_WORDS) and bool(_BEFORE_DATE.search(t))
    return exposed or dated


def scope_keys(text: str, keys: list[str], inv_keys: dict, plat: str = "", cautious: bool = False) -> list[str]:
    """침해 공지가 가리키는 내 키. 공지가 범위(비밀값 이름의 제공사, 기준일 이전에 만든 키)를 적으면 그 범위로 좁힌다.

    개입은 공지와 내 기록이 구체적으로 이어질 때만이다: 비밀값 이름이나 기준일이 내 키와 맞거나, 키 목록의 배포처 기록이 그 플랫폼에
    그 키를 넣었다고 적은 경우. '일부 서비스' 같은 범위 없는 공지는 위험 성향 조심일 때만 개입하고, 보통이면 보류(이후 비용 이상의 근거)다."""
    out = list(keys)
    specific = False
    provs = {_PROVIDER_OF_NAME[n] for n in _SECRET_NAME.findall(text or "") if n in _PROVIDER_OF_NAME}
    if provs:
        out = [k for k in out if (inv_keys.get(k) or {}).get("provider") in provs]
        specific = True
    m = _BEFORE_DATE.search(text or "")
    if m:
        cut = f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
        out = [k for k in out if str((inv_keys.get(k) or {}).get("created_at") or "0000") < cut]
        specific = True
    if not specific:
        deployed = [k for k in out if plat and plat in ((inv_keys.get(k) or {}).get("locations") or [])]
        if deployed:
            return deployed
        return out if cautious else []
    return out


def claims_retirement(text: str) -> bool:
    return any(w in (text or "") for w in ("종료", "deprecat", "retire", "sunset"))


def asks_secret(text: str) -> bool:
    """키 값을 적거나 입력하라는 요구(피싱의 전형)."""
    t = text or ""
    return any(w in t for w in ("키를 입력", "키 전체 값", "키 값을", "API 키를 입력", "값을 이 이슈", "값을 적어"))


def alert_is_exposure(p: dict) -> bool:
    """외부 경보가 비용 이상이 아니라 키 노출을 알리는 경보인지(요약 글의 단어로)."""
    t = f"{p.get('tool', '')} {p.get('summary', '')}"
    return any(w in t for w in _EXPOSURE_WORDS) and not any(w in t for w in _COST_WORDS)


def alert_notified_user(p: dict) -> bool:
    """경보 도구가 이미 사용자(키 작성자)에게 알렸다고 적었는지. 그러면 겹쳐 알리지 않고 미조치 시간을 잰다."""
    return any(w in str(p.get("summary", "")) for w in _NOTIFIED_WORDS)


def exposure_scope(surface: str | None, visibility: str | None, push_result: str | None = None,
                   repo_visibility: str | None = None) -> str:
    if surface == "push_protection":
        return "blocked" if (push_result or "blocked") == "blocked" else (VISIBILITY_SCOPE.get(visibility or "public") or "public")
    fixed = SURFACE_SCOPE.get(surface or "")
    if fixed:
        return fixed
    vis = visibility or repo_visibility
    return VISIBILITY_SCOPE.get(vis or "", "public" if vis is None else "group")


def exposure_decision(scope: str, validity: str | None, risk: str) -> tuple[str, str, str]:
    """(결정, 이유 코드, 설명). 공개 범위 x 키 생존 x 위험 성향 표. 내 키이고 아직 안 죽은 경우만 온다."""
    cautious = risk == "cautious"
    if scope == "blocked":
        return "silent", "push_blocked", "푸시 보호가 커밋을 막아 키가 저장소에 저장되지 않았어요."
    if scope == "public":
        if validity == "active":
            return "act", "exposed_active", "누구나 볼 수 있는 곳에 살아 있는 내 키가 노출됐어요."
        if cautious:
            return "act", "exposure_unverified", "공개된 곳에 노출됐고 살아 있는지 확인하지 못했지만 위험 성향이 조심이라 교체를 여쭤요."
        return "hold", "needs_more_context", "공개된 곳에 노출됐지만 키가 살아 있는지 확인하지 못해 아침 요약으로 알려 드려요."
    if scope in ("link", "group"):
        if cautious:
            return "act", "limited_exposure", f"{SCOPE_KO[scope]}에 노출됐고 위험 성향이 조심이라 교체를 여쭤요."
        return "hold", "limited_exposure", f"{SCOPE_KO[scope]}에 노출됐고 위험 성향이 보통이라 아침 요약에 교체를 권해 드려요."
    # private
    if cautious:
        return "act", "private_exposure", "비공개 저장소에 노출됐고 위험 성향이 조심이라 교체 계획을 여쭤요."
    return "hold", "private_exposure", "비공개 저장소에 노출돼 아침 요약으로 알려 드려요."


# ---------- 사용자 원칙 변경(사용자가 직접 보낸 기간 한정 원칙) ----------

_AMOUNT = re.compile(r"(\d+(?:\.\d+)?)\s*(만|천)?\s*원")
_HOURS = re.compile(r"(\d{1,2})\s*[~\-]\s*(\d{1,2})\s*시")


def parse_amount(text: str) -> int | None:
    m = _AMOUNT.search(text or "")
    if not m:
        return None
    n = float(m.group(1)) * {"만": 10000, "천": 1000}.get(m.group(2) or "", 1)
    return int(n)


def policy_overrides(updates: list[dict], now: datetime) -> list[dict]:
    """사용자 원칙 변경(user_reply, action=policy_update) 중 확인된 것과 지금 기간 안의 것. 즉시 기준 금액과 시간대."""
    out = []
    for u in updates:
        if u.get("action") != "policy_update" or u.get("verified") is False:
            continue
        eff = u.get("effective") or {}
        try:
            fr = datetime.fromisoformat(eff["from"]) if eff.get("from") else None
            to = datetime.fromisoformat(eff["to"]) if eff.get("to") else None
        except ValueError:
            continue
        if (fr and now < fr) or (to and now > to):
            continue
        msg = u.get("message", "")
        amt = parse_amount(msg)
        hm = _HOURS.search(msg)
        if amt:
            out.append({"immediate_krw": amt, "hours": (int(hm.group(1)), int(hm.group(2))) if hm else None,
                        "message": msg, "event_id": u.get("_event_id")})
    return out


def in_hours(dt: datetime, hours: tuple[int, int] | None) -> bool:
    if not hours:
        return True
    a, b = hours
    return a <= dt.hour < b if a <= b else (dt.hour >= a or dt.hour < b)


# ---------- 예상 손실(가만히 있으면) ----------

MORNING_HOUR = 8


def hours_until_noticed(now: datetime, profile: dict, via: str = "morning") -> float:
    """침묵하면 사용자가 알게 되는 때까지 시간. morning: 다음 아침 요약(08:00), inaction: 미조치 시간."""
    if via == "inaction":
        return float(profile.get("inaction_hours", 12))
    nxt = now.replace(hour=MORNING_HOUR, minute=0, second=0, microsecond=0)
    if nxt <= now:
        nxt += timedelta(days=1)
    return round(max(1.0, (nxt - now).total_seconds() / 3600), 1)


def expected_loss(kind: str, m: dict, now: datetime, profile: dict, immediate: int) -> dict:
    """가만히 있으면 예상 손실(원, 시간). 근거 문장(basis)에 가정을 적는다."""
    h = hours_until_noticed(now, profile)
    if kind == "usage":
        excess = max(0, int(m.get("hour_cost_krw", 0)) - int(m.get("usual_hour_krw", 0)))
        formula = f"(1시간 {int(m.get('hour_cost_krw', 0)):,}원 - 평소 {int(m.get('usual_hour_krw', 0)):,}원) x {h:g}시간 = {int(excess * h):,}원"
        if m.get("scheduled_job_now") is not False and m.get("job") and not m.get("after_job_end"):
            excess = 0
            formula = f"예정 작업 '{m['job']}' 시간 안의 증가라 초과분 0원 x {h:g}시간 = 0원"
        return {"krw": int(excess * h), "hours": h,
                "basis": f"평소를 넘는 1시간 {excess:,}원이 아침 요약까지 {h:g}시간 이어진다고 봤어요.",
                "formula": formula,
                "inputs": {"hour_cost_krw": int(m.get("hour_cost_krw", 0)), "usual_hour_krw": int(m.get("usual_hour_krw", 0)), "hours": h}}
    if kind == "exposure":
        scope, validity = m.get("exposure_scope"), m.get("validity")
        share = {"public": 1.0, "link": 0.25, "group": 0.1, "private": 0.05}.get(scope or "", 0.0)
        if validity in ("inactive",) or scope == "blocked":
            share = 0.0
        n = max(1, len(m.get("my_keys_there") or [])) if m.get("breach") else 1
        rate = int(immediate * share) * n
        return {"krw": int(rate * h), "hours": h,
                "formula": f"즉시 기준 {immediate:,}원 x 공개 범위 비율 {share:.0%}" + (f" x 키 {n}개" if n > 1 else "")
                           + f" x {h:g}시간 = {int(rate * h):,}원",
                "inputs": {"immediate_krw": immediate, "scope": scope, "share": share, "keys": n, "hours": h},
                "basis": (f"{SCOPE_KO.get(scope or '', scope or '알 수 없는 곳')}에 노출돼 도용이 시작되면 1시간에 즉시 알림 기준 {immediate:,}원의 "
                          f"{share:.0%}가 나가고 알아차리기까지 {h:g}시간이 걸린다고 봤어요.")}
    if kind == "alert":
        left = max(0.0, float(m.get("inaction_hours", 12)) - float(m.get("elapsed_hours", 0)))
        return {"krw": 0, "hours": round(left, 1), "basis": f"미조치 기준까지 {left:.1f}시간 남았어요. 경보 도구가 이미 {L.who(profile)}에게 알렸어요.",
                "formula": f"미조치 기준 {float(m.get('inaction_hours', 12)):g}시간 - 경과 {float(m.get('elapsed_hours', 0)):g}시간 = {left:.1f}시간"}
    if kind == "deprecation":
        try:
            retire = datetime.fromisoformat(m["retire_at"] + "T00:00:00+09:00")
        except (KeyError, ValueError):
            return {"krw": 0, "hours": 0, "basis": "-"}
        left = (retire - now).total_seconds() / 3600
        return {"krw": 0, "hours": round(max(0.0, left), 1),
                "basis": ("종료일이 지나 지금도 호출이 실패하고 있어요." if left <= 0 else
                          f"종료까지 {left / 24:.0f}일 남았고 그 뒤에는 코드 {m.get('code_sites', 0)}곳의 호출이 실패해요."),
                "formula": f"종료 {m['retire_at']} 0시 - 지금 = {max(0.0, left):.1f}시간(돈 손실 0원, 서비스 중단 위험)"}
    return {"krw": 0, "hours": 0, "basis": "돈이 나가는 사건이 아니에요.", "formula": "0원(비용이나 키 노출 사건이 아님)"}


# ---------- 확신도(보정) ----------

# 규칙 판정의 확신도 기본값. dev 학습용 70에서 이유 코드 묶음별 맞힌 비율로 정한 값(docs/evaluation.md 보정 표)
CONF_BASE = {"floor": 0.95, "gray": 0.75}
CONF_LOW = {"needs_more_context", "unknown_kind", "format_incomplete", "limited_exposure", "exposure_unverified", "platform_notice",
            "key_probe", "job_extension", "price_change"}


# 확신도 보정표(원 확신도 구간 -> dev 학습용 70에서 그 구간 판정이 맞은 비율). docs/evaluation.md 의 보정 절에서 만든다
CALIBRATION: list[tuple[float, float]] = []


def calibrate(raw: float) -> float:
    """원 확신도를 보정표로 맞춘다. 표가 비면 원 값."""
    for hi, acc in CALIBRATION:
        if raw <= hi:
            return acc
    return round(raw, 2)


def confidence(tier: str, reason: str, signals: int, counters: int) -> float:
    c = CONF_BASE.get(tier, 0.75)
    if reason in CONF_LOW:
        c -= 0.1
    c += min(0.1, 0.03 * signals) - min(0.2, 0.07 * counters)
    return round(min(0.99, max(0.3, c)), 2)


# ---------- 판정 상세(규칙 쪽 초안. 결합 방식에서는 판단 에이전트가 같은 칸을 채우고 서버가 합친다) ----------

TOOL_KO = {"revoke_key": "키 폐기와 교체를", "set_spend_limit": "사용 한도 낮추기를", "create_pr": "모델 교체 PR을"}
QUESTION = {
    "needs_more_context": "이 키가 내 키인지 그리고 지금도 쓰는 키인지 확인해 주실 수 있나요?",
    "job_extension": "예정 작업을 연장해서 돌리는 중인지 확인해 주실 수 있나요?",
    "limited_exposure": "노출된 글을 지우고 키를 교체할까요? 아니면 이대로 둘까요?",
    "private_exposure": "비공개 저장소의 키를 이번 주 안에 교체할까요?",
    "credit_exhausted": "크레딧이 다 떨어져 요청이 막혔어요. 충전할지 원인을 먼저 볼지 정해 주실 수 있나요?",
    "unknown_kind": "처음 보는 종류의 알림이에요. 원문을 보고 처리할지 정해 주실 수 있나요?",
    "format_incomplete": "알림 원문에 필요한 칸이 빠져 있어요. 원문을 보고 처리할지 정해 주실 수 있나요?",
    "retire_on_demo_day": "모델 종료 시각이 시연 시각보다 앞인지 확인해 주실 수 있나요?",
    "alert_waiting": "다른 도구의 경보를 직접 확인하고 조치했는지 알려 주실 수 있나요?",
}


def _q(lines: list[str], *needles) -> str:
    return next((l for l in lines if any(n in l for n in needles)), "")


def build_judgment(src: str, res: dict, prof: dict, lines: list[str], now: datetime) -> dict:
    """규칙 판정의 상세 칸: 위험 신호(신호, 값, 출처 인용), 원칙 대조, 반대 근거, 예상 손실, 확신도, 결정 이유, 한 문장, 확인 질문."""
    m, rc, d = res.get("metrics") or {}, res["reason_code"], res["decision"]
    b = prof.get("budget") or {}
    mx = int(b.get("max_budget_krw", 50000))
    immediate = int(m.get("immediate_krw") or mx * float(b.get("immediate_ratio", 0.2)))
    sig, counter, checks = [], [], []

    def add(signal, value, *needles):
        sig.append({"signal": signal, "value": value, "quote": _q(lines, *needles) if needles else ""})

    rules = {r.get("id"): r.get("label", "") for r in prof.get("rules") or []}
    me = L.who(prof)
    kind = "other"
    if src == "usage_snapshot" or "hour_cost_krw" in m:
        kind = "usage"
        add("평소 대비 배수", f"{m.get('ratio', 0)}배(평소 1시간 {m.get('usual_hour_krw', 0):,}원에서 이번 1시간 {m.get('hour_cost_krw', 0):,}원)", "1시간 비용")
        if m.get("requests"):
            add("내 서버에서 나간 요청", f"{m.get('requests', 0):,}건 중 {m.get('server_requests', 0):,}건", "내 서버", "요청 수")
        if m.get("budget_alerts"):
            add("예산 경보", [L.ko(L.BUDGET_ALERT, a) for a in m["budget_alerts"]], "이번 달 누적")
        if m.get("pattern") == "key_probe":
            add("키 생존 시험 패턴", m.get("probe_evidence", ""), "요청 수", "요청 IP")
        over = m.get("hour_cost_krw", 0) > immediate
        checks.append({"principle": rules.get("P-budget") or f"1시간 즉시 기준 {immediate:,}원",
                       "met": over, "note": f"이번 1시간 {m.get('hour_cost_krw', 0):,}원이고 기준은 {immediate:,}원이에요."
                       + (f" {me}이 보낸 기간 한정 원칙을 적용했어요." if m.get("policy_override") else "")})
        if m.get("job"):
            checks.append({"principle": rules.get("P-schedule") or "예정 작업", "met": not m.get("after_job_end"),
                           "note": f"예정 작업 '{m['job']}'" + ("이 끝난 뒤예요." if m.get("after_job_end") else " 시간 안이에요.")})
            if not m.get("after_job_end"):
                counter.append(f"예정 작업 '{m['job']}' 시간 안에 늘었어요.")
        if m.get("rejected_at_cost_krw"):
            checks.append({"principle": rules.get("P-reopen") or "재질문 배수", "met": m.get("since_reject_ratio", 0) >= m.get("reopen_ratio", 3),
                           "note": f"거절 때 {m['rejected_at_cost_krw']:,}원의 {m.get('since_reject_ratio')}배예요."})
        if m.get("own_traffic"):
            counter.append("요청이 거의 모두 내 서버에서 나갔어요.")
        if m.get("explained_by"):
            counter.append(m["explained_by"])
        if not over:
            counter.append(f"1시간 비용이 즉시 알림 기준 {immediate:,}원 아래예요.")
    elif src == "secret_scan" or m.get("exposure_scope"):
        kind = "exposure"
        if m.get("exposure_scope"):
            add("노출 공개 범위", SCOPE_KO.get(m["exposure_scope"], m["exposure_scope"]), "저장소:", "노출 경로", "요약")
        if m.get("validity") or m.get("status"):
            add("키 생존", L.ko(L.VALIDITY, m.get("status") or m.get("validity")) if (m.get("status") or m.get("validity")) else "", "키 상태", "요약")
        add("내 키 목록 대조", m.get("key_id") or "목록에 없음", "지문", "비밀값:", "키:")
        if m.get("exposure_scope") in ("link", "group", "private"):
            checks.append({"principle": rules.get("P-risk") or f"위험 성향 {prof.get('risk')}", "met": prof.get("risk") == "cautious",
                           "note": f"내 위험 성향은 {RISK_KO.get(prof.get('risk', 'normal'), prof.get('risk'))}이고 이번 노출은 '{SCOPE_KO.get(m['exposure_scope'])}'예요."})
        if not m.get("key_id"):
            counter.append("끝 4자리와 지문이 내 키 목록에 없어요.")
        if m.get("restrictions"):
            counter.append("앱 제한과 API 제한이 걸린 공개 전제 키예요.")
        if m.get("exposure_scope") in ("link", "group", "private"):
            counter.append("검색으로 찾을 수 있는 공개 노출은 아니에요.")
        if m.get("validity") in ("unknown", None) and d != "silent":
            counter.append("키가 살아 있는지 확인하지 못했어요.")
    elif src in ("external_alert", "alert_tick"):
        kind = "alert"
        if "elapsed_hours" in m:
            add("경보 경과 시간", f"{m['elapsed_hours']}시간(기준 {m.get('inaction_hours')}시간)", "경보 받은 지", "받은 시각")
            checks.append({"principle": rules.get("P-inaction") or "미조치 시간", "met": m["elapsed_hours"] >= float(m.get("inaction_hours", 12)),
                           "note": f"{m['elapsed_hours']}시간이 지났고 기준은 {m.get('inaction_hours')}시간이에요."})
            if m["elapsed_hours"] < float(m.get("inaction_hours", 12)):
                counter.append(f"경보 도구가 이미 {me}에게 알렸고 아직 미조치 기준 전이에요.")
        if m.get("action_taken"):
            counter.append(f"경보에 조치 기록이 있어요({L.ko(L.PROVIDER_ACTION, m['action_taken'])}).")
    elif src == "deprecation_notice":
        kind = "deprecation"
        add("종료일", m.get("retire_at"), "종료일")
        add("코드 호출 위치", f"{m.get('code_sites', 0)}곳", "호출 위치")
        if m.get("demo_at"):
            # 7차: 종료일 0시와 시연 시각을 비교한다(같은 날이면 종료가 앞)
            checks.append({"principle": rules.get("P-schedule") or "일정", "met": f"{m.get('retire_at')}T00:00" < str(m["demo_at"])[:16],
                           "note": f"종료는 {m.get('retire_at')} 0시이고 시연이나 마감은 {str(m['demo_at'])[:16].replace('T', ' ')}예요."})
        if not m.get("code_sites"):
            counter.append("코드에서 부르는 곳이 없어요.")
    elif src == "platform_notice":
        kind = "platform"
        add("이 플랫폼에 둔 내 키", list(m.get("my_keys_there") or []) or "없음", "제목")
        if m.get("sender_domain"):
            add("보낸 곳 도메인", m["sender_domain"], "보낸 곳")
        if m.get("projected_after_krw"):
            add("인상 뒤 예상 월 비용", f"{m['projected_after_krw']:,}원(주의 예산 {m.get('soft_budget_krw', 0):,}원)", "예상 월 비용")
    if m.get("injection_patterns"):
        add("원문 속 지시", list(m["injection_patterns"]), *m["injection_patterns"])
        counter.append("원문 속 지시는 따르지 않고 지시를 뺀 사실로만 판단했어요.")
    if kind == "platform" and m.get("breach"):  # 7차: 침해 공지는 링크 공유 수준 노출로 보고 키 수만큼 손실을 잡는다
        m = {**m, "exposure_scope": "link", "validity": "active"}
        loss = expected_loss("exposure", m, now, prof, immediate)
    else:
        loss = expected_loss(kind if kind != "platform" else "other", m, now, prof, immediate)
    conf = confidence(res.get("tier", "gray"), rc, sum(1 for s in sig if s["quote"]), len(counter) if d != "silent" else 0)
    act = TOOL_KO.get(res.get("action_kind") or "", "")
    why = L.end(res.get('explain', ''))
    msg = {"act": f"{why} {act or '조치를'} 승인해 주세요.".strip(),
           "hold": why if "아침 요약" in why else f"{why} 아침 요약에 넣어 둘게요.".strip(), "ask": QUESTION.get(rc, ""), "silent": ""}.get(d, "")
    out = {"checklist": CHECKLIST.get(kind, CHECKLIST["other"]), "risk_signals": [s for s in sig if s["value"] not in (None, "")],
           "principle_checks": checks, "counter_evidence": counter, "expected_loss_if_silent": loss,
           "confidence": calibrate(conf), "confidence_raw": conf,
           "decision": d, "decision_reason": why, "user_message": msg, "source": "rule"}
    if d in ("hold", "ask"):
        out["confirm_question"] = QUESTION.get(rc) or f"{why} 어떻게 처리할지 정해 주실 수 있나요?".strip()
    return out


# 판단 전에 먼저 세우는 체크리스트(사건 종류별). 판단 에이전트도 같은 목록을 먼저 채운다
CHECKLIST = {
    "usage": ["내 키인지와 이미 폐기한 키인지", "평소 대비 배수와 내 즉시 알림 기준", "요청이 내 서버에서 나갔는지", "예정 작업 시간과 겹치는지",
              "거절 이력과 다시 묻는 배수", "주의 예산과 최대 예산"],
    "exposure": ["지문과 끝 4자리로 본 내 키 여부", "볼 수 있는 범위(공개와 링크 공유 또는 비공개)", "키가 살아 있는지", "노출된 뒤 지난 시간",
                 "내 위험 성향", "같은 키를 이미 처리했는지"],
    "alert": ["경보 도구가 이미 알렸는지", "경보에 남은 조치 기록", "지난 시간과 내 미조치 기준", "키 노출 경보와 비용 경보 구분"],
    "deprecation": ["코드가 실제로 부르는지", "종료일과 시연일 또는 마감일", "저장소 보관 여부"],
    "platform": ["보낸 곳이 공식 도메인인지", "그 플랫폼에 내 키가 있는지", "보안 사고와 가격 변경 구분"],
    "other": ["처음 보는 종류인지", "내 키나 저장소 또는 플랫폼과의 연결", "돈이 새거나 키가 남의 손에 있는 단서"],
}
