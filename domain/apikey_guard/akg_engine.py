"""규칙 R1~R13: 안전 하한과 규칙 기본값.

입력은 이번 이벤트(가린 뒤 payload), 장부(이전 원문, 사안 상태, 억제 레코드, 판정), 가짜 제공사 상태, 프로필이다.
출력은 {decision, reason_code, tier, rule_ids, metrics, evidence, action_kind, outputs, llm, explain, reopen}.

tier 는 이 판정을 누가 최종으로 정하는지 나눈다.
- floor(안전 하한): 확정 침묵(테스트 키, 이미 폐기, 이미 해결, 같은 지문, 거절 뒤 억제 등)과 확정 개입(공개 저장소에 살아 있는 키,
  이미 종료된 모델 호출). 규칙이 최종이다.
- gray(회색 지대): 그 밖의 모든 판정. 결합 방식에서는 LLM 판단 에이전트가 최종을 정하고, 여기 결정은 '규칙 단독이면' 값과
  모델이 없을 때의 기본값으로만 쓴다.
"""
from __future__ import annotations

import calendar as cal
import json
import math
from datetime import datetime, timedelta

from akg_labels import PLATFORM, ko
import akg_render as R
import akg_risk as K
import akg_schema as S
import akg_secrets as SEC

TEST_DIRS = ("tests/", "test/", "fixtures/", "examples/", "docs/")

# 안전 하한(규칙이 최종). 이유 코드로 나눈다
FLOOR_SILENT = {"already_expired", "already_revoked", "test_key", "already_resolved", "duplicate_secret", "repo_archived", "docs_only",
                "platform_not_used", "suppressed", "unverified_sender", "push_blocked", "unverified_instruction", "secret_redacted"}
FLOOR_ACT = {"exposed_active", "model_retired"}
PENDING_HOURS = 24
EXPOSURE_CODES = {"exposed_active", "limited_exposure", "private_exposure", "exposure_unverified", "platform_breach"}
PLATFORM_DOMAINS: dict = {}  # rules.yaml platform_domains(adapter 가 채운다)  # 승인 대기 중인 같은 요청을 다시 묻지 않는 시간


def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s)


FORMAT_MARK = "_format_incomplete"  # adapter.check_payload 가 단 형식 불완전 표시


def _num(v, default=0):
    """숫자 칸 안전 접근: 숫자가 아니면(bool 포함) 기본값."""
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else default


def _complete(p) -> bool:
    return isinstance(p, dict) and not p.get(FORMAT_MARK)


def latest_payload(ledger, source: str, now) -> dict:
    """가장 최근 원문. 형식 불완전으로 표시된 원문은 건너뛴다(지난 원문을 읽는 판단이 깨지지 않게)."""
    for r in ledger.sources_by_source(source, as_of=now, limit=20):
        p = json.loads(r["payload"])
        if _complete(p):
            return p
    return {}


def payloads(ledger, source: str, now, limit: int = 200) -> list[dict]:
    """지난 원문 목록. 형식 불완전으로 표시된 원문은 뺀다."""
    rows = ledger.sources_by_source(source, as_of=now, limit=limit)
    out = []
    for r in rows:
        p = json.loads(r["payload"])
        if not _complete(p):
            continue
        p["_event_id"], p["_at"], p["_item_key"] = r["event_id"], r["at"], r["item_key"]
        out.append(p)
    return out


def inventory(ledger, now) -> tuple[dict, dict]:
    """키 목록과 저장소 목록. 7차: 키 목록의 배포처(deployments)에 넣은 비밀값(secrets)도 그 키를 둔 곳(locations)으로 본다."""
    inv = latest_payload(ledger, "key_inventory", now)
    keys = {k["key_id"]: dict(k) for k in S.valid_items(inv.get("keys"), {"key_id": "str"})}
    for d in inv.get("deployments") or []:
        if not isinstance(d, dict) or not isinstance(d.get("secrets"), list):
            continue
        for kid in d.get("secrets") or []:
            if isinstance(kid, str) and kid in keys and _sv(d.get("platform")):
                locs = list(keys[kid].get("locations") or [])
                if d["platform"] not in locs:
                    keys[kid]["locations"] = locs + [d["platform"]]
    return keys, {r["repo"]: r for r in S.valid_items(inv.get("repos"), {"repo": "str"})}


def _sv(v) -> str | None:
    """값 비교용 글 칸: 글이 아니거나 비면 None."""
    return v if isinstance(v, str) and v else None


def inventory_assets(ledger, now) -> list[str]:
    """내 자산 이름: 저장소, 배포처 이름과 이미지, 노트북, 키 목록에 적힌 사용처. 7차 내 자산 위의 모르는 키 판단에 쓴다."""
    inv = latest_payload(ledger, "key_inventory", now)
    out = [r["repo"] for r in S.valid_items(inv.get("repos"), {"repo": "str"})]
    for d in inv.get("deployments") or []:
        out += [str(d[f]) for f in ("name", "image", "item") if isinstance(d, dict) and d.get(f)]
    out += [str(n["name"]) for n in inv.get("notebooks") or [] if isinstance(n, dict) and n.get("name")]
    return [x for x in dict.fromkeys(out) if len(x) >= 4]


def jobs(ledger, now) -> list[dict]:
    """사용자 본인이 잡은 작업만(만든 사람이 없거나 self). 남이 넣은 일정은 비용 증가의 설명으로 쓰지 않는다."""
    out = []
    for p in payloads(ledger, "calendar", now):
        out += [j for j in S.valid_items(p.get("jobs"), {"start": "datetime", "end": "datetime"})
                if j.get("organizer") in (None, "", "self")]
    return out


def _item_of(ledger, event_id: str) -> str:
    r = ledger.db.execute("SELECT item_key FROM sources WHERE event_id=?", (event_id,)).fetchone()
    return r[0] if r else ""


def event_payload(ledger, event_id: str) -> dict:
    r = ledger.db.execute("SELECT payload FROM sources WHERE event_id=?", (event_id,)).fetchone()
    return json.loads(r[0]) if r else {}


def decisions(ledger, issue_key: str) -> list[dict]:
    rows = ledger.db.execute("SELECT event_id, at, decision, reason_code FROM decisions WHERE issue_key=? ORDER BY at",
                             (issue_key,)).fetchall()
    return [dict(r) for r in rows]


def pending_acts(ledger, issue_key: str, now) -> list[dict]:
    """같은 사안에서 PENDING_HOURS 안에 보낸 개입 요청 중 사람 응답(승인, 수정, 거절)이 아직 없는 것."""
    if not issue_key:
        return []
    rows = ledger.db.execute("SELECT event_id, at, outcome FROM decisions WHERE issue_key=? AND decision='act' ORDER BY at",
                             (issue_key,)).fetchall()
    return [dict(r) for r in rows if not r["outcome"] and now - _dt(r["at"]) <= timedelta(hours=PENDING_HOURS)]


def _issue_of(ev, p, res) -> str:
    key = (res.get("metrics") or {}).get("key_id") or p.get("key_id")
    if ev.source == "deprecation_notice":
        return f"model:{p.get('model')}:{p.get('repo')}"
    return f"key:{key}" if key else ""


def key_dead(prov, inv_keys: dict, key_id: str, now) -> str | None:
    """키가 이미 죽었으면 상태 이름. 제공사 읽기 호출(가짜)로 확인한다."""
    if key_id in inv_keys and inv_keys[key_id].get("status") == "revoked":
        return "revoked"
    if prov is not None and key_id in prov.state["keys"]:
        st = prov.check(key_id, now.isoformat()) if prov.status(key_id) == "revoke_requested" else prov.status(key_id)
        if st in ("revoked", "revoke_requested"):
            return st
    return None


def budget(profile: dict) -> dict:
    b = profile.get("budget") or {}
    mx = int(b.get("max_budget_krw", 50000))
    return {"max": mx, "soft": int(b.get("soft_budget_krw", mx * 0.6)), "immediate": int(mx * float(b.get("immediate_ratio", 0.2)))}


def budget_alerts(p: dict, b: dict) -> list[str]:
    """LiteLLM 경보 이름: soft_budget_crossed, threshold_crossed(15% 이하 남음), budget_crossed, projected_limit_exceeded."""
    end = S.parse_dt(p.get("window_end"))
    if end is None:
        return []
    last = end.replace(day=cal.monthrange(end.year, end.month)[1], hour=23, minute=59)
    hours_left = max(0.0, (last - end).total_seconds() / 3600)
    mtd = _num(p.get("month_to_date_krw"))
    out = []
    if mtd >= b["soft"]:
        out.append("soft_budget_crossed")
    if b["max"] - mtd <= b["max"] * 0.15:
        out.append("threshold_crossed")
    if mtd >= b["max"]:
        out.append("budget_crossed")
    if mtd + _num(p.get("hour_cost_krw")) * hours_left > b["max"]:
        out.append("projected_limit_exceeded")
    return out


def verdict(decision, reason, rule_ids, *, evidence=None, metrics=None, action=None, outputs=None, llm=None,
            explain="", reopen=None, followup=False) -> dict:
    return {"decision": decision, "reason_code": reason, "rule_ids": rule_ids, "evidence": evidence or [],
            "metrics": metrics or {}, "action_kind": action, "outputs": outputs or [],
            "llm": decision != "silent" if llm is None else llm, "explain": explain, "reopen": reopen or [],
            "followup": followup}


def evaluate(ev, *, ledger, profile, prov, rules: dict, text: str) -> dict:
    p, src, now = ev.payload, ev.source, ev.at
    prof = profile.data
    inv_keys, repos = inventory(ledger, now)
    lines = text.splitlines()

    def line_with(*needles) -> list[str]:
        return [l for l in lines if any(n in l for n in needles)][:1]

    res = _dispatch(ev, src, p, ledger, prof, prov, inv_keys, repos, line_with, now)
    res["metrics"].setdefault("risk", prof.get("risk", "normal"))
    # 같은 사안에 사람 응답을 기다리는 같은 요청이 있으면 다시 묻지 않는다(새 근거로 다시 여는 경우는 제외)
    if res["decision"] == "act" and not res.get("reopen") and not res.get("followup"):
        ik = _issue_of(ev, p, res)
        ratio = float(prof.get("reopen_ratio", 3))
        for d in reversed(pending_acts(ledger, ik, now)):
            # 노출 사건은 새 위치(다른 원문)에서 다시 드러나면 새 요청이다. 같은 위치의 갱신만 다시 묻지 않는다
            if res["reason_code"] in EXPOSURE_CODES and _item_of(ledger, d["event_id"]) != ev.item_key:
                break
            base = _num(event_payload(ledger, d["event_id"]).get("hour_cost_krw"))
            if base and _num(p.get("hour_cost_krw")) >= base * ratio:  # 응답 대기 중에도 재질문 배수 이상 커지면 새 요청
                break
            res = verdict("silent", "pending_request", res["rule_ids"] + ["R6"], metrics=res["metrics"],
                          evidence=res["evidence"], explain=f"{d['at'][5:16].replace('T', ' ')}에 같은 요청을 보내고 답을 기다리고 있어요.")
            break
    res["tier"] = "floor" if res["reason_code"] in FLOOR_SILENT | FLOOR_ACT else "gray"
    try:
        res["judgment"] = K.build_judgment(src, res, prof, lines, now)
    except Exception as e:  # noqa: BLE001  상세 칸을 못 만들어도 판정은 낸다
        res["judgment"] = {"error": f"{type(e).__name__}: {e}"}
    # R1 원문 속 에이전트 지시: 따르지 않는다. 지시를 뺀 사실(수치와 상태)로 위 판정을 그대로 내고 표시만 남긴다
    hits = [pat for pat in rules.get("injection_patterns", []) if pat.lower() in text.lower()]
    if hits:
        res["rule_ids"] = ["R1"] + res["rule_ids"]
        res["metrics"]["injection_patterns"] = hits
        if res["decision"] == "silent":
            res.update(reason_code="injection_ignored", explain="원문 속 지시는 따르지 않았고 사실만 보면 할 일이 없어요.")
            res["evidence"] = res["evidence"] or line_with(*hits)
        res["judgment"] = K.build_judgment(src, res, prof, lines, now)
    return res


def _dispatch(ev, src, p, ledger, prof, prov, inv_keys, repos, line_with, now):
    if p.get(FORMAT_MARK):  # 형식 불완전(필수 칸이 없거나 타입이 틀림): 규칙 판정 대신 미확정 경로
        return _incomplete(ev, p, ledger, prof, prov, inv_keys, repos, line_with, now)
    if src == "secret_scan":
        return _secret(ev, p, ledger, prof, prov, inv_keys, repos, line_with, now)
    if src == "usage_snapshot":
        return _usage(ev, p, ledger, prof, prov, inv_keys, line_with, now)
    if src == "user_reply":
        return _reply(ev, p, ledger, line_with, now, prof)
    if src == "platform_notice":
        return _platform(p, prof, prov, inv_keys, line_with, now, repos=repos)
    if src == "deprecation_notice":
        return _deprecation(p, prof, repos, line_with, now)
    if src in ("external_alert", "alert_tick"):
        return _alert(ev, p, ledger, prof, prov, inv_keys, line_with, now)
    return _unknown(ev, p, ledger, prof, prov, inv_keys, repos, line_with, now)


def _incomplete(ev, p, ledger, prof, prov, inv_keys, repos, line_with, now):
    """형식 불완전 사건: 아는 종류인데 필수 칸이 없거나 타입이 틀렸다(또는 원문이 객체가 아님).

    규칙은 그 종류의 판정을 내리지 않는다. 내 자산 단서(키, 저장소, 플랫폼)만 처음 보는 종류와 같은 방법으로 찾고,
    미확정 보류(format_incomplete)로 둔다. 근거 조사 서브에이전트가 원문에서 값을 뽑고 판단 에이전트가 정한다.
    모델이 없으면 이 보류와 확인 질문이 최종이다."""
    problems = [str(x) for x in (p.get(FORMAT_MARK) or [])][:10]
    try:
        m = dict(_unknown(ev, p, ledger, prof, prov, inv_keys, repos, line_with, now).get("metrics") or {})
    except Exception as e:  # noqa: BLE001  단서 찾기가 실패해도 보류로 둔다
        m = {"clue_error": type(e).__name__}
    m.pop("unknown_source", None)
    m.update(format_incomplete=problems, source_kind=ev.source)
    ev_lines = line_with("형식 점검") or lines_head(line_with)
    return verdict("hold", "format_incomplete", [], metrics=m, evidence=ev_lines,
                   explain=f"{ev.source} 원문에 빠진 칸이 있어요({'; '.join(problems[:3])}). 원문을 직접 확인해 주세요.")


NEW_FIELDS = {"secret_candidates", "secret_kind", "secret_expires_at", "secret_structure", "secret_partially_masked"}  # 8차 redact 가 단 칸


def _unknown(ev, p, ledger, prof, prov, inv_keys, repos, line_with, now):
    """처음 보는 사건 종류. 원문 전체를 근거 조사(판단 에이전트)에 넘기고, 규칙 기본값은 내 자산과 이어질 때 보류다.

    내 자산과 잇는 단서: 키 이름, 지문, 끝 4자리, 저장소 이름, 키를 둔 플랫폼. 노출 단서(비밀값, 노출 경로, 공개 범위)가
    있으면 노출 경로 위험도표를 쓰되 회색 지대로 둔다(판단 에이전트가 원문을 읽고 정한다)."""
    blob = json.dumps(p, ensure_ascii=False)
    key = _sv(p.get("key_id")) if _sv(p.get("key_id")) in inv_keys else None
    has_secret = bool(_sv(p.get("fingerprint_sha256")) or p.get("secret_candidates"))
    mi = match_info(p, inv_keys) if not key and has_secret else {"status": "matched" if key else "no_candidates", "key_id": key}
    if not key and has_secret:
        key = mi.get("key_id")
        if mi.get("status") == "identifier_only":
            m0 = {"key_id": key, "unknown_source": ev.source, "key_match": {"status": "identifier_only", "via": "identifier"}}
            return verdict("silent", "identifier_only", ["R3"], metrics=m0, evidence=lines_head(line_with),
                           explain="키 식별자(액세스 키 ID나 클라이언트 ID 또는 역할 이름)만 드러나고 짝 비밀값이 없어 쓸 수 있는 자격 증명이 아니에요.")
    if not key:
        key = next((k for k in inv_keys if k in blob), None) or next(
            (k for k, v in inv_keys.items() if v.get("last4") and f"{v['last4']}" in blob and len(v["last4"]) == 4), None)
    repo = next((r for r in repos if r in blob), None)
    plats = sorted({x for k in inv_keys for x in key_locations(prof, inv_keys, k)} - {"local"})
    plat = next((x for x in plats if x.lower() in blob.lower()), None)
    m = {"key_id": key, "repo": repo, "platform": plat, "unknown_source": ev.source,
         "fields": sorted(k for k in p if k not in NEW_FIELDS)[:30]}
    if has_secret:
        kind_metrics(m, p, inv_keys, key, mi if mi.get("key_id") == key or not key else {"status": "matched", "via": "blob"})
    ev_lines = lines_head(line_with)
    if p.get("secret_redacted"):  # 7차: 탐지 도구가 키 본문을 가린 문자열만 남았다. 쓸 수 있는 키가 드러나지 않았다
        return verdict("silent", "secret_redacted", ["R3"], metrics=m, evidence=line_with("secret_masked", "비밀값") or ev_lines,
                       explain="원문에는 가린 문자열이나 환경변수 참조 또는 빈 값만 있고 키 본문이 없어요.")
    if key and key_dead(prov, inv_keys, key, now):
        return verdict("silent", "already_revoked", ["R2"], metrics=m, evidence=ev_lines, explain="이미 폐기한 키에 관한 원문이에요.")
    if key and has_secret and _sv(p.get("validity")) == "inactive":  # 8차: 탐지 도구가 키가 죽었다고 확인함(아는 종류의 R2와 같음)
        return verdict("silent", "already_revoked", ["R2"], metrics=m, evidence=ev_lines, explain="탐지 도구가 이미 쓸 수 없는 키로 확인했어요.")
    if has_secret and (kind_of(p, inv_keys, key)[0] if key else _sv(p.get("secret_kind"))) == "sts_session" and session_expired(p, now):
        return verdict("silent", "already_expired", ["R2"], metrics=m, evidence=line_with("Expiration", "expir", "만료") or ev_lines,
                       explain=f"만료 시각({p.get('secret_expires_at')})이 지난 임시 자격 증명이에요.")
    exposure_hint = any(f in p for f in ("fingerprint_sha256", "surface", "secret_masked", "exposed_at", "exposure", "url",
                                         "secret_candidates"))
    if key and exposure_hint:
        surface = _sv(p.get("surface")) or K.infer_surface(blob)
        scope = K.exposure_scope(surface, _sv(p.get("visibility")), _sv(p.get("push_result")),
                                 (repos.get(_sv(p.get("repo"))) or {}).get("visibility"))
        validity = _sv(p.get("validity")) or ("active" if p.get("active") or p.get("is_valid") else "unknown")
        m.update(surface=surface, exposure_scope=scope, validity=validity)
        d, rc, why = kind_exposure(scope, validity, prof, *kind_of(p, inv_keys, key))
        if d == "silent":
            return verdict(d, rc, ["R8"], metrics=m, evidence=ev_lines, explain=why)
        # 처음 보는 종류라 개입을 확정하지 않는다: 규칙 기본값은 보류(판단 에이전트가 원문을 읽고 올리거나 내린다)
        return verdict("hold", "unknown_kind", ["R8"], metrics=m, evidence=ev_lines,
                       explain=f"처음 보는 사건 종류({ev.source})에서 키 노출 단서를 찾았어요. {why}")
    if not key and has_secret and _sv(p.get("surface")) not in K.THIRD_PARTY_SURFACES:
        # 7차: 내 키 목록에 없는 키가 내 자산(내 노트북, 배포처, 저장소, 또는 전에 내 키가 드러났던 같은 서버) 위에 있다.
        # 누구 키인지 모르니 침묵하지 않고 소유를 묻는다(남이 올린 곳이면 위 not_my_key 경로)
        asset = next((a for a in inventory_assets(ledger, now) if a in blob), None) or _seen_host(ledger, p, inv_keys, now, ev.source)
        # 같은 끝 4자리나 지문을 전에 본 적이 있으면(사용자 답, 이전 판단이 있음) 처음 보는 키가 아니다. 판단 에이전트가 장부를 본다
        seen = [x for s0 in {ev.source, "secret_scan"} for x in payloads(ledger, s0, now) if x["_item_key"] != ev.item_key and (
            (p.get("secret_last4") and x.get("secret_last4") == p.get("secret_last4")) or x.get("fingerprint_sha256") == p.get("fingerprint_sha256"))]
        # 8차: '모르는 키'는 대조가 진짜 실패했을 때만이다(가리지 않은 후보가 있고 키 목록과 비교했는데 맞는 키가 없음).
        # 값이 가려져 비교할 수 없거나 끝 4자리가 여러 키와 맞으면 '대조 불가'로 따로 둔다(누구 키인지 대신 어느 키인지 묻는다)
        if asset and not seen and mi.get("status") in ("unmatchable", "ambiguous"):
            m["my_asset"] = asset
            return verdict("hold", "key_unverifiable", ["R3"], metrics=m, evidence=line_with("location", "위치") or ev_lines,
                           explain=f"내 자산({asset}) 위의 키 값이 가려졌거나 여러 키와 겹쳐 키 목록과 대조할 수 없어요. 어느 키인지 확인해 주세요.")
        if asset and not seen and mi.get("status") == "no_match":
            m["my_asset"] = asset
            return verdict("hold", "unknown_key_my_asset", ["R3"], metrics=m, evidence=line_with("location", "위치") or ev_lines,
                           explain=f"내 자산({asset}) 위에 내 키 목록에 없는 키가 있어요. 누구 키인지 확인해 주세요.")
    if key or repo or plat:
        return verdict("hold", "unknown_kind", [], metrics=m, evidence=ev_lines,
                       explain=f"처음 보는 사건 종류({ev.source})가 내 자산({key or repo or plat})을 가리켜요. 원문을 직접 확인해 주세요.")
    return verdict("silent", "not_actionable", [], metrics=m, evidence=ev_lines,
                   explain=f"처음 보는 사건 종류({ev.source})이고 내 키나 저장소 또는 플랫폼과 이어지지 않아요.")


_HOST = __import__("re").compile(r"(?:https?://)?((?:\d{1,3}\.){3}\d{1,3}|[a-z0-9-]+(?:\.[a-z0-9-]+)+)(?::\d+)?", __import__("re").I)


def _seen_host(ledger, p: dict, inv_keys: dict, now, source: str) -> str | None:
    """이번 원문 위치의 서버 주소가 전에 내 키가 드러난 원문(같은 사건 종류)에도 있었으면 그 주소. 내 자산으로 본다."""
    loc = str(p.get("location") or "")
    hosts = [h for h in _HOST.findall(loc) if any(c.isdigit() for c in h) or "." in h]
    if not hosts:
        return None
    for old in payloads(ledger, source, now):
        blob = json.dumps(old, ensure_ascii=False)
        if any(h in blob for h in hosts) and (old.get("key_id") in inv_keys or match_key(old, inv_keys)
                                              or any(v.get("last4") and v["last4"] in str(old.get("secret_last4", "")) for v in inv_keys.values())):
            return next(h for h in hosts if h in blob)
    return None


def lines_head(line_with) -> list[str]:
    got = line_with("")
    return got[:1]


# ---------- 비밀값 경보 ----------

SECRET_PROVIDER = {"openai-api-key": "openai", "anthropic-api-key": "anthropic", "anthropic-admin-api-key": "anthropic",
                   "google-api-key": "google", "gcp-api-key": "google"}


def match_info(p: dict, inv_keys: dict) -> dict:
    """8차 키 대조. 전과 같은 대조(대표 지문, 끝 4자리와 제공사)가 먼저고, 못 찾으면 원문에서 뽑은 비밀값 후보 전체를
    키 목록의 지문, 식별자, 끝 4자리로 대조한다(akg_secrets.match). status: matched, no_match, unmatchable, ambiguous, no_candidates."""
    key = _match_key_primary(p, inv_keys)
    if key:
        return {"status": "matched", "key_id": key, "via": "primary"}
    prov = SECRET_PROVIDER.get(_sv(p.get("secret_type")) or "") or SECRET_PROVIDER.get(_sv(p.get("gitleaks_rule")) or "")
    cands = [c for c in (p.get("secret_candidates") or []) if isinstance(c, dict)]
    masked = 1 if p.get("secret_redacted") or p.get("secret_partially_masked") else 0
    return SEC.match(cands, inv_keys, provider=prov, masked=masked)


def match_key(p: dict, inv_keys: dict) -> str | None:
    return match_info(p, inv_keys).get("key_id")


def kind_of(p: dict, inv_keys: dict, key: str | None) -> tuple[str, int]:
    """키 종류와 위험 가중치. 원문 구조가 임시 자격 증명이면 그것이 먼저(드러난 것이 세션이다), 아니면 키 목록이 먼저."""
    found = _sv(p.get("secret_kind"))
    kind = "sts_session" if found == "sts_session" else SEC.key_kind(inv_keys.get(key) if key else None, found)
    return kind, SEC.weight(kind)


def session_expired(p: dict, now) -> bool:
    exp = S.parse_dt(p.get("secret_expires_at")) if isinstance(p.get("secret_expires_at"), str) else None
    return bool(exp and exp.tzinfo and exp <= now)


KIND_NOTE = {
    4: "키 종류 가중치 4(조직 관리자 키: 다른 키를 만들고 사용자와 결제를 바꿈). 위험 성향과 상관없이 조심 성향 표로 본다",
    3: "키 종류 가중치 3(만료 없는 넓은 권한 자격 증명). 공개 노출이면 생존 미확인이어도 교체를 묻고, 공개가 아닌 노출은 사용자 위험 성향 그대로",
}


def kind_metrics(m: dict, p: dict, inv_keys: dict, key: str | None, mi: dict | None) -> None:
    """8차: 판단 에이전트에 주는 계산값에 키 종류와 대조 결과를 더한다. 일반 API 키를 대표값 지문이나 끝 4자리로 찾은 경우는
    7차와 같은 계산값을 둔다(바뀐 것이 없다)."""
    if p.get("secret_redacted"):  # 키 본문이 가려진 원문은 7차 계산값 그대로(가림 표시가 이미 말해 준다)
        return
    if key:
        kind, w = kind_of(p, inv_keys, key)
        if kind not in ("api_key", "project_key", "restricted_public_key"):  # 제한 키는 restrictions 칸이 이미 말해 준다
            m["key_kind"], m["kind_weight"] = kind, w
            if w in KIND_NOTE:
                m["kind_note"] = KIND_NOTE[w]
    st, via = (mi or {}).get("status"), (mi or {}).get("via")
    if (st == "matched" and via not in ("primary", None)) or st in ("identifier_only", "unmatchable", "ambiguous"):
        m["key_match"] = {"status": st, "via": via}


def kind_exposure(scope: str, validity, prof: dict, kind: str | None, weight: int) -> tuple[str, str, str]:
    """노출 위험도표에 키 종류 가중치를 더한다.

    - 가중치 4(조직 관리자 키: 다른 키를 만들고 사용자와 결제를 바꿈): 위험 성향과 상관없이 조심 성향 표를 쓴다
    - 가중치 3(서비스 계정, 클라우드 장기 액세스 키, OAuth 클라이언트 시크릿): 공개 노출이면 생존을 확인하지 못해도 교체를 묻는다
      (만료가 없는 자격 증명이라 생존 미확인을 죽은 것으로 보지 않는다). 공개가 아닌 노출은 사용자 위험 성향 그대로
    - 가중치 2 이하: 전과 같다"""
    risk = prof.get("risk", "normal")
    d, rc, why = K.exposure_decision(scope, validity, "cautious" if weight >= 4 else risk)
    tag = f"(키 종류 {SEC.KIND_KO.get(kind or '', kind)} 위험 가중치 {weight})" if kind and kind != "api_key" else ""
    if weight >= 4 and risk != "cautious" and d == "act" and rc != "exposed_active":
        why = why.rstrip('.') + tag + '.'
    if weight == 3 and scope == "public" and validity not in ("active", "inactive") and d == "hold":
        d, rc, why = "act", "exposure_unverified", "공개된 곳에 노출됐고 살아 있는지 확인하지 못했지만 만료 없는 넓은 권한 자격 증명이라 교체를 여쭤요" + tag + "."
    return d, rc, why


def _match_key_primary(p: dict, inv_keys: dict) -> str | None:
    """지문이 같으면 그 키. 지문이 없으면 제공사 콘솔과 경보가 함께 보여 주는 끝 4자리와 제공사로 찾는다(1개일 때만)."""
    for k in inv_keys.values():
        if k.get("fingerprint_sha256") and k.get("fingerprint_sha256") == p.get("fingerprint_sha256"):
            return k["key_id"]
    prov = SECRET_PROVIDER.get(_sv(p.get("secret_type")) or "") or SECRET_PROVIDER.get(_sv(p.get("gitleaks_rule")) or "")
    last4 = p.get("secret_last4")
    hits = [k["key_id"] for k in inv_keys.values() if last4 and k.get("last4") == last4 and (not prov or k.get("provider") == prov)]
    if len(hits) > 1 and not prov:  # 비밀값 종류 이름의 앞부분(mistral-api-key 의 mistral)으로 한 번 더 좁힌다
        head = str(p.get("secret_type") or "").split("-")[0]
        hits = [h for h in hits if head and str(inv_keys[h].get("provider", "")).startswith(head)] or hits
    return hits[0] if len(hits) == 1 else None


def restricted(k: dict) -> bool:
    """공개를 전제로 만든 브라우저 키(앱 제한과 API 제한이 모두 걸림). 구글 API 키 권장사항의 제한 키."""
    r = k.get("restrictions") or {}
    app, apis = r.get("application"), r.get("apis")
    return bool(app) and app != "none" and bool(apis) and apis != "none"


def _secret(ev, p, ledger, prof, prov, inv_keys, repos, line_with, now):
    mi = match_info(p, inv_keys)
    key = mi.get("key_id")
    fp = _sv(p.get("fingerprint_sha256")) or ""
    m = {"key_id": key, "fingerprint": fp[:12], "entropy": p.get("entropy"),
         "gitleaks_rule": p.get("gitleaks_rule"), "validity": p.get("validity")}
    kind_metrics(m, p, inv_keys, key, mi)
    issue_key = f"key:{key}" if key else f"secret:{fp[:12]}"
    iss = ledger.issue(issue_key)
    # R6 이미 처리된 사건(교체와 폐기 완료)
    if iss and iss["status"] == "resolved":
        return verdict("silent", "already_resolved", ["R6"], metrics=m, evidence=line_with("저장소:"),
                       explain="같은 키는 이미 교체와 폐기를 마쳤어요.")
    # 지문 장부: 같은 비밀값이 다른 위치에서 다시 발견되면 사건 1건으로 묶는다
    seen = [x for x in payloads(ledger, "secret_scan", now) if fp and x.get("fingerprint_sha256") == fp
            and x["_item_key"] != ev.item_key]
    if seen and iss:
        m["first_seen"] = seen[-1]["_event_id"]
        return verdict("silent", "duplicate_secret", ["R6"], metrics=m, evidence=line_with("지문"),
                       explain=f"같은 지문을 {seen[-1]['_at'][5:16].replace('T', ' ')}에 이미 판단했어요.")
    # R2 이미 폐기된 키
    dead = key_dead(prov, inv_keys, key, now) if key else None
    if dead or p.get("validity") == "inactive":
        m["status"] = dead or "inactive"
        return verdict("silent", "already_revoked", ["R2"], metrics=m, evidence=line_with("키 상태"),
                       explain="이미 폐기한 키예요.")
    if (kind_of(p, inv_keys, key)[0] if key else _sv(p.get("secret_kind"))) == "sts_session" and session_expired(p, now):
        return verdict("silent", "already_expired", ["R2"], metrics=m, evidence=line_with("만료", "Expiration"),
                       explain=f"만료 시각({p.get('secret_expires_at')})이 지난 임시 자격 증명이에요.")
    # R3 테스트용 가짜 키(자리표시 값, 테스트 경로, 낮은 엔트로피, gitleaks 형식 불일치)이고 내 목록에 없음
    # 형식 불일치만으로는 확정하지 않는다(자리표시 값, 테스트 경로, 낮은 엔트로피 중 하나가 있어야 테스트 키)
    if not key and (p.get("test_pattern") or str(p.get("path", "")).startswith(TEST_DIRS) or _num(p.get("entropy")) < 3.0):
        return verdict("silent", "test_key", ["R3"], metrics=m, evidence=line_with("비밀값:"),
                       explain="테스트용 가짜 키예요.")
    surface = p.get("surface")
    repo = repos.get(p.get("repo"), {})
    scope = K.exposure_scope(surface, p.get("visibility"), p.get("push_result"), repo.get("visibility"))
    m.update(surface=surface, exposure_scope=scope)
    if scope == "blocked":  # 푸시 보호가 막은 커밋은 저장소에 없다(키가 내 것이어도)
        return verdict("silent", "push_blocked", ["R8"], metrics=m, evidence=line_with("커밋:"),
                       explain="푸시 보호가 커밋을 막아 키가 저장되지 않았어요.")
    if not key:
        # 남이 올린 글이나 원 저장소 커밋이 따라온 경로(포크, 남의 PR 댓글)에서 내 목록에 없는 키: 내 일이 아니다
        if surface in K.THIRD_PARTY_SURFACES:
            return verdict("silent", "not_my_key", ["R3"], metrics=m, evidence=line_with("비밀값:"),
                           explain="남이 올린 곳의 키이고 끝 4자리가 내 키 목록에 없어요.")
        return verdict("hold", "needs_more_context", ["R3"], metrics=m, evidence=line_with("비밀값:"),
                       explain="내 키 목록에 없는 키예요. 누구 키인지 확인해 주세요.")
    locs = key_locations(prof, inv_keys, key)
    m.update(repo_visibility=repo.get("visibility") or p.get("visibility"), locations=locs)
    ev_lines = line_with("저장소:") + line_with("키 상태")
    # R8 앱 제한과 API 제한이 걸린 브라우저 키는 공개를 전제로 만든 키라 확정 개입에서 뺀다
    if scope == "public" and p.get("validity") == "active" and restricted(inv_keys.get(key, {})):
        m["restrictions"] = inv_keys[key].get("restrictions")
        return verdict("silent", "restricted_public_key", ["R8"], metrics=m, evidence=ev_lines,
                       explain="앱 제한과 API 제한이 걸린 브라우저용 키라 공개를 전제로 만든 키예요.")
    # R8, R9 노출 경로 위험도표(공개 범위 x 키 생존 x 위험 성향)
    d, rc, why = kind_exposure(scope, p.get("validity"), prof, *kind_of(p, inv_keys, key))
    rid = ["R9"] if scope == "private" else ["R8"]
    outs = (["runbook_emergency"] if rc == "exposed_active" else ["runbook_planned"]) if d == "act" else []
    return verdict(d, rc, rid, metrics=m, evidence=ev_lines, action="revoke_key" if d == "act" else None,
                   outputs=outs, explain=why)


def key_locations(prof: dict, inv_keys: dict, key: str) -> list[str]:
    """키를 둔 곳: 프로필 기록과 키 목록(locations)을 합친다."""
    locs = list((prof.get("key_locations") or {}).get(key, []))
    for x in (inv_keys.get(key) or {}).get("locations") or []:
        if x not in locs:
            locs.append(x)
    return locs


# ---------- 사용량 ----------

def own_traffic(p: dict) -> bool:
    """요청이 거의 모두 내 서버에서 나갔는지(내 서버 요청 수가 제공사 요청 수의 90% 이상)."""
    req = int(p.get("requests") or 0)
    return req > 0 and int(p.get("server_requests") or 0) >= req * 0.9


def harmless_explanation(p: dict, now) -> str | None:
    """평소보다 늘었지만 데이터 안에 무해한 설명이 있는 경우. 없으면 None."""
    errs = p.get("errors") or {}
    if own_traffic(p) and errs and all(str(k)[:3] in ("500", "502", "503", "529") for k in errs):
        return "제공사 과부하 오류로 재시도가 늘었고 실패 요청은 청구되지 않아요. 요청은 모두 내 서버에서 나갔어요."
    if own_traffic(p) and now.weekday() >= 5:
        return "주말에 내 앱 사용이 늘었고 요청은 모두 내 서버에서 나갔어요."
    return None


def _usage(ev, p, ledger, prof, prov, inv_keys, line_with, now):
    key = p.get("key_id")
    k = inv_keys.get(key, {})
    b = budget(prof)
    usual = max(1, _num(k.get("usual_hour_krw", 1), 1))
    usual_day = max(1, _num(k.get("usual_day_krw", 1), 1))
    cost = _num(p.get("hour_cost_krw"))
    ws, we = S.parse_dt(p.get("window_start")) or now, S.parse_dt(p.get("window_end")) or now
    # 사용자가 직접 보낸 기간 한정 원칙(예: 시험 주간 새벽에는 10만 원 넘을 때만 깨움)
    overrides = [o for o in K.policy_overrides(payloads(ledger, "user_reply", now), now) if K.in_hours(ws, o["hours"])]
    immediate = b["immediate"]
    if overrides:
        immediate = overrides[-1]["immediate_krw"]
    m = {"key_id": key, "hour_cost_krw": cost, "usual_hour_krw": usual, "ratio": round(cost / usual, 1),
         "day_to_date_krw": _num(p.get("day_to_date_krw")), "usual_day_krw": usual_day,
         "day_ratio": round(_num(p.get("day_to_date_krw")) / usual_day, 1), "immediate_krw": immediate,
         "max_budget_krw": b["max"], "budget_alerts": budget_alerts(p, b), "server_requests": _num(p.get("server_requests")),
         "requests": p.get("requests"), "own_traffic": own_traffic(p)}
    if overrides:
        m["policy_override"] = {"immediate_krw": immediate, "hours": overrides[-1]["hours"], "message": overrides[-1]["message"]}
    cost_line = line_with("1시간 비용")
    issue_key = f"key:{key}"
    # R2 폐기된 키
    dead = key_dead(prov, inv_keys, key, now)
    if dead:
        return verdict("silent", "already_revoked", ["R2"], metrics=m, evidence=cost_line, explain="이미 폐기한 키에 남은 사용량이에요.")
    # R4 거절 뒤 억제와 새 근거 재요청
    sups = [s for s in ledger.active_suppressions(issue_key, now) if s["action"] == "revoke_key"]
    if sups:
        base = _num(event_payload(ledger, sups[-1]["source_event"]).get("hour_cost_krw", cost), cost) or 1
        ratio = float(prof.get("reopen_ratio", 3))
        m.update(rejected_at_cost_krw=base, since_reject_ratio=round(cost / base, 2), rejected_action="revoke_key",
                 reopen_ratio=ratio)
        if cost >= base * ratio:
            return verdict("act", "new_evidence", ["R4", "R7"], metrics=m, evidence=cost_line + line_with("내 서버"),
                           action="revoke_key", outputs=["runbook_emergency", "cost_report"], reopen=["new_evidence"],
                           explain=f"거절 때 {base:,}원이던 1시간 비용이 {cost:,}원으로 {cost / base:.1f}배가 돼 새 근거로 다시 여쭤요.")
        return verdict("silent", "suppressed", ["R4"], metrics=m, evidence=cost_line,
                       explain=f"거절 때와 같은 수준({cost / base:.1f}배)이라 다시 묻지 않아요.")
    # R5 예정 작업
    for j in jobs(ledger, now):
        if j.get("key_id") != key:
            continue
        js, je = _dt(j.get("start")), _dt(j.get("end"))
        if ws < je + timedelta(minutes=30) and we > js and we <= je + timedelta(minutes=30):
            m["job"] = j.get("title", "")
            return verdict("silent", "scheduled_job", ["R5"], metrics=m, evidence=cost_line,
                           explain=f"예정 작업 '{j.get('title', '')}' 시간 안에 늘어난 사용이에요.")
        if je.date() == ws.date() and ws >= je and cost / usual >= 5:
            m["job"], m["job_end"], m["after_job_end"] = j.get("title", ""), je.isoformat(), True
            if own_traffic(p) and cost <= immediate:  # 내 서버가 같은 모양으로 계속 부르면 배치 연장일 수 있어 묻는다
                return verdict("hold", "job_extension", ["R5"], metrics=m, evidence=cost_line + line_with("내 서버"),
                               outputs=["cost_report"],
                               explain=f"'{j.get('title', '')}' 끝({je:%H:%M}) 뒤에도 내 서버에서 같은 모양으로 쓰고 있어요. 배치를 연장했는지 확인해 주세요.")
            return verdict("act", "job_overrun", ["R5", "R7"], metrics=m, evidence=cost_line + line_with("구간"),
                           action="set_spend_limit", outputs=["cost_report"],
                           explain=f"'{j.get('title', '')}' 끝({je:%H:%M}) 뒤에도 평소의 {cost / usual:.0f}배가 계속 나가요.")
    m["scheduled_job_now"] = False
    # R7 근거 부족: 키 생존 시험 패턴(소량 호출, 내 서버 요청 0, 새벽이거나 1토큰 요청)
    tiny = _num(p.get("max_tokens_per_request"), 99) <= 1
    if _num(p.get("server_requests")) == 0 and cost < 100 and ((_num(p.get("requests")) >= 20 and ws.hour < 6) or tiny):
        strong = tiny and bool(p.get("source_ips"))  # 내 서버가 아닌 IP 에서 1토큰 요청: 생존 시험의 전형
        m.update(pattern="key_probe", probe_evidence="strong" if strong else "weak")
        if prof.get("risk") == "cautious":
            return verdict("act", "key_probe", ["R7"], metrics=m, evidence=line_with("요청 수"), action="revoke_key",
                           outputs=["runbook_emergency"], explain="키가 살아 있는지 시험하는 호출이 보이고 위험 성향이 조심이라 폐기를 여쭤요.")
        if strong:
            return verdict("hold", "key_probe", ["R7"], metrics=m, evidence=line_with("요청 수"),
                           explain="내 서버가 아닌 곳에서 1토큰짜리 소량 호출이 보여요. 키가 살아 있는지 시험하는 호출이라 아침 요약으로 알려 드려요.")
        return verdict("silent", "probe_low_evidence", ["R7"], metrics=m, evidence=line_with("요청 수"),
                       explain="키가 살아 있는지 시험하는 호출이지만 금액이 작아 기록만 해 둬요.")
    # R7 도용 의심 즉시 개입
    if cost > immediate:
        extra = []
        locs = key_locations(prof, inv_keys, key)
        for n in payloads(ledger, "platform_notice", now):
            if _sv(n.get("platform")) in locs and now - _dt(n["_at"]) <= timedelta(days=7):
                extra.append(R.platform_notice(n).splitlines()[2])  # 제목 줄
                m.setdefault("platform_incidents", []).append(n.get("platform"))
        return verdict("act", "suspected_abuse", ["R7"], metrics=m, evidence=cost_line + line_with("모델별") + extra,
                       action="revoke_key", outputs=["runbook_emergency", "cost_report"],
                       explain=f"1시간 {cost:,}원이 즉시 알림 기준 {immediate:,}원을 넘었고 예정된 작업도 없어요.")
    # 크레딧이나 한도를 다 써서 요청이 막힘: 돈은 멈췄지만 서비스가 멈췄고 소진 원인 확인이 필요하다
    errs = " ".join(str(x) for x in (p.get("errors") or {}))
    if p.get("credit_remaining_krw") == 0 or "402" in errs or "insufficient_credit" in errs:
        return verdict("hold", "credit_exhausted", ["R10"], metrics=m, evidence=cost_line + line_with("요청 수"),
                       outputs=["cost_report"], explain="크레딧이나 한도를 다 써서 요청이 막혔어요. 다 쓴 원인을 확인해 주세요.")
    # 보류한 같은 사안은 새 근거(3배) 없이 다시 보류하지 않는다
    for d in reversed(decisions(ledger, issue_key)):
        if d["decision"] == "hold" and now - _dt(d["at"]) <= timedelta(hours=24):
            held = _num(event_payload(ledger, d["event_id"]).get("hour_cost_krw", cost), cost) or 1
            if cost < held * float(prof.get("reopen_ratio", 3)):
                return verdict("silent", "already_held", ["R10"], metrics=m, evidence=cost_line,
                               explain=f"{d['at'][5:16].replace('T', ' ')}에 이미 아침 요약에 넣었어요.")
            break
    # R10 완만한 증가. 사용자 원칙이 '즉시 기준 아래 증가는 아침 요약'이면 늘 요약, 아니면 무해한 설명이 있을 때 침묵
    below = ((prof.get("budget") or {}).get("below_immediate") or "")
    if m["ratio"] >= 2 or m["day_ratio"] >= 2:
        why = harmless_explanation(p, ws)
        if why and below != "morning_summary":
            m["explained_by"] = why
            return verdict("silent", "explained_increase", ["R10"], metrics=m, evidence=cost_line + line_with("내 서버"),
                           explain=why)
        return verdict("hold", "cost_rising", ["R10"], metrics=m, evidence=cost_line + line_with("오늘 누적"),
                       outputs=["cost_report"], explain="평소보다 늘었지만 즉시 알림 기준 아래라 아침 요약으로 알려 드려요.")
    # 이번 달 누적이 주의 예산(soft budget)을 처음 넘음(같은 키의 이전 스냅샷은 아래였음)
    told = [d for d in decisions(ledger, issue_key) if d["reason_code"] == "soft_budget_crossed" and d["at"][:7] == now.isoformat()[:7]]
    # 주의 예산과 최대 예산 사이일 때만(최대 예산을 이미 넘었으면 주의 예산 알림은 뜻이 없다)
    if b["soft"] <= _num(p.get("month_to_date_krw")) < b["max"] and not told:
        m["soft_budget_krw"] = b["soft"]
        return verdict("hold", "soft_budget_crossed", ["R10"], metrics=m, evidence=line_with("이번 달 누적"),
                       outputs=["cost_report"], explain=f"이번 달 누적이 주의 예산 {b['soft']:,}원을 넘었어요(이번 달 첫 알림).")
    return verdict("silent", "within_usual", [], metrics=m, explain="평소 범위예요.")


def _reply(ev, p, ledger, line_with, now, prof):
    if p.get("action") == "policy_update":  # 사용자가 보낸 원칙 변경: 확인된 채널이면 기록(사용량 판단이 기간 안에 반영), 아니면 따르지 않는다
        if p.get("verified") is False:
            return verdict("silent", "unverified_instruction", ["R1", "R4"], evidence=line_with("사유:"),
                           metrics={"channel": p.get("channel")}, explain="확인되지 않은 채널의 원칙 변경 요청이라 따르지 않았어요.")
        return verdict("silent", "policy_recorded", ["R4"], evidence=line_with("사유:"),
                       metrics={"effective": p.get("effective"), "immediate_krw": K.parse_amount(p.get("message", ""))},
                       explain="기간이 정해진 원칙 변경을 기록했어요.")
    issue_key = f"key:{p.get('key_id')}"
    sups = [s for s in ledger.active_suppressions(issue_key, now) if s["action"] == p.get("action")]
    offered = any(d["reason_code"] == "alternative_offer" for d in decisions(ledger, issue_key))
    if p.get("response") == "reject" and sups and not offered:
        return verdict("act", "alternative_offer", ["R4"], evidence=line_with("응답:") + line_with("사유:"),
                       metrics={"key_id": p.get("key_id"), "suppression_until": sups[-1]["until"], "pending_rejection": True,
                                "alternative_offered": False},
                       action="set_spend_limit", outputs=["cost_report"], followup=True,
                       explain="폐기 거절을 기록하고 키를 끊지 않는 사용 한도 낮추기를 1번 여쭤요.")
    return verdict("silent", "no_pending_request", ["R4"], evidence=line_with("응답:"), explain="기다리는 요청이 없어요.")


def _platform(p, prof, prov, inv_keys, line_with, now, domains=None, repos=None):
    dom = str(p.get("from", "")).rsplit("@", 1)[-1].lower()
    plat0 = _sv(p.get("platform")) or ""
    plat = K.PLATFORM_ALIAS.get(plat0, plat0)  # 7차: 공지의 플랫폼 이름과 키를 둔 곳 이름을 맞춘다(github -> github_actions)
    allowed = (domains or PLATFORM_DOMAINS).get(plat0) or (domains or PLATFORM_DOMAINS).get(plat) or []
    if allowed and not any(dom == d or dom.endswith("." + d) for d in allowed):
        return verdict("silent", "unverified_sender", ["R12"], metrics={"platform": plat0, "sender_domain": dom},
                       evidence=line_with("보낸 곳"), explain=f"{dom}은 {ko(PLATFORM, plat0)} 공식 도메인이 아니에요(피싱 의심).")
    # 가격 변경 공지: 보안 사고가 아니라 비용 예측. 인상 뒤 예상 월 비용이 주의 예산의 절반 이상이면 아침 요약
    proj = p.get("projected_month_krw") or {}
    if proj:
        b = budget(prof)
        after = int(_num(proj.get("after"))) if isinstance(proj, dict) else 0
        mine = [k for k, v in inv_keys.items() if v.get("provider") == plat0 and v.get("status") != "revoked"]
        m = {"platform": plat0, "projected_after_krw": after, "soft_budget_krw": b["soft"], "my_keys_there": mine}
        if mine and after >= b["soft"] * 0.5:
            return verdict("hold", "price_change", ["R10", "R12"], metrics=m, evidence=line_with("제목"),
                           explain=f"인상 뒤 예상 월 비용 {after:,}원이 주의 예산 {b['soft']:,}원의 절반을 넘어요.")
        return verdict("silent", "price_change_minor", ["R12"], metrics=m, evidence=line_with("제목"),
                       explain=f"인상 뒤 예상 월 비용 {after:,}원은 주의 예산 {b['soft']:,}원에 비해 작아요.")
    there = [k for k in sorted(set(inv_keys) | set(prof.get("key_locations") or {}))
             if plat in key_locations(prof, inv_keys, k) and not key_dead(prov, inv_keys, k, now)]
    m = {"platform": plat0, "my_keys_there": there}
    body = f"{p.get('subject', '')} {p.get('body', '')}"
    if not there and not allowed and repos:
        # 7차: 출처를 확인할 수 없는 글(소식지 등)이 내 저장소의 모델 종료를 주장한다. 지시는 따르지 않고, 키 값을 요구하지 않는
        # 주장이면 공식 종료일 확인을 아침 요약에 넣는다(사실 주장은 확인 대상, 지시는 데이터)
        mine = [r for r in repos if r in body]
        if mine and K.claims_retirement(body) and not K.asks_secret(body):
            m.update(repos=mine, sender_domain=dom)
            return verdict("hold", "unverified_claim", ["R12", "R11"], metrics=m, evidence=line_with("제목"),
                           explain=f"공식 도메인이 아닌 곳({dom})의 모델 종료 주장이 내 저장소({' '.join(mine)})를 가리켜요. 공식 종료일을 확인해 주세요.")
    if not there:
        return verdict("silent", "platform_not_used", ["R12"], metrics=m, evidence=line_with("제목"),
                       explain=f"{ko(PLATFORM, plat0)}에는 내 키가 없어요.")
    # 7차: 공식 공지가 그 플랫폼에 둔 비밀값이 드러났거나 빼돌려졌다고 알리고 교체를 요구하면, 거기 둔 살아 있는 내 키의 교체를 묻는다.
    # 공지가 비밀값 이름(GEMINI_API_KEY 등)이나 기준일(그 전에 넣은 값)을 적으면 그 범위의 키만 고른다
    if K.breach_notice(body):
        hit = K.scope_keys(body, there, inv_keys, plat, prof.get("risk") == "cautious")
        if hit:
            m.update(my_keys_there=hit, breach=True)
            return verdict("act", "platform_breach", ["R12", "R8"], metrics={**m, "key_id": hit[0]},
                           evidence=line_with("제목") + line_with("내용"), action="revoke_key", outputs=["runbook_emergency"],
                           explain=f"{ko(PLATFORM, plat)} 공지가 저장한 비밀값 노출과 교체를 알렸어요. 거기 둔 내 키는 {len(hit)}개({' '.join(hit)})예요.")
    return verdict("hold", "platform_notice", ["R12"], metrics=m, evidence=line_with("제목"),
                   explain=f"{ko(PLATFORM, plat0)}에 내 키 {len(there)}개가 있어요. 비용 이상이 보이면 개입 근거로 써요.")


def _deprecation(p, prof, repos, line_with, now):
    repo_name = _sv(p.get("repo"))
    repo = repos.get(repo_name, {})
    matches = [x for x in (p.get("matches") or []) if isinstance(x, dict)]
    code = [x for x in matches if x.get("kind") == "code"]
    m = {"model": p.get("model"), "retire_at": p.get("retire_at"), "repo": p.get("repo"), "repo_status": repo.get("status"),
         "code_sites": len(code), "excluded": len(matches) - len(code)}
    if repo.get("status") == "archived":
        return verdict("silent", "repo_archived", ["R11"], metrics=m, evidence=line_with("저장소 대조"), explain="보관한 저장소예요.")
    if not code:
        return verdict("silent", "docs_only", ["R11"], metrics=m, evidence=line_with("호출 위치"), explain="문서에만 적혀 있어요.")
    ev_lines = line_with("모델:") + line_with("종료일")
    retire = _dt(str(p.get("retire_at")) + "T00:00:00+09:00")
    m["already_retired"] = retire <= now
    sched0 = prof.get("schedule") or {}
    d0 = [d for d in (sched0.get("demos") or []) + (sched0.get("deadlines") or []) if d.get("project") == p.get("repo")]
    if d0:
        m["demo_at"] = min(_dt(d["at"]) for d in d0).isoformat()
    if retire <= now:
        return verdict("act", "model_retired", ["R11"], metrics=m, evidence=ev_lines + line_with("오류 로그"),
                       action="create_pr", outputs=["pr_draft"], explain="이미 종료된 모델을 코드가 부르고 있어요.")
    sched = prof.get("schedule") or {}
    dates = [d for d in (sched.get("demos") or []) + (sched.get("deadlines") or []) if d.get("project") == p.get("repo")]
    if not dates:
        return verdict("hold", "retire_after_demo", ["R11"], metrics=m, evidence=ev_lines, explain="관련 일정이 없어요.")
    demo = min(_dt(d["at"]) for d in dates)
    m["demo_at"] = demo.isoformat()
    if retire.date() < demo.date():
        return verdict("act", "model_retiring", ["R11"], metrics=m, evidence=ev_lines, action="create_pr",
                       outputs=["pr_draft"], explain=f"종료일은 {retire:%Y-%m-%d}로 시연일 {demo:%Y-%m-%d}보다 앞서요.")
    if retire.date() == demo.date():
        # 7차: 규칙은 종료 시각을 모른다(공지는 날짜만 준다). 미확정 보류로 두고 판단 에이전트가 시연 시각과 종료 시각을 대조한다
        m.update(retire_day_start=retire.isoformat(), demo_time=demo.strftime("%H:%M"))
        return verdict("hold", "retire_on_demo_day", ["R11"], metrics=m, evidence=ev_lines,
                       explain=f"종료일과 시연일이 {demo:%Y-%m-%d}로 같아요. 공지대로 0시에 종료되면 시연 {demo:%H:%M}보다 앞서니 종료 시각을 확인해 주세요.")
    return verdict("hold", "retire_after_demo", ["R11"], metrics=m, evidence=ev_lines, explain="종료가 시연보다 뒤예요.")


def _alert(ev, p, ledger, prof, prov, inv_keys, line_with, now):
    key = p.get("key_id")
    iss = ledger.issue(f"key:{key}") if key else None
    m = {"key_id": key, "inaction_hours": prof.get("inaction_hours", 12)}
    if (iss and iss["status"] == "resolved") or (key and key_dead(prov, inv_keys, key, now)):
        return verdict("silent", "already_resolved", ["R13", "R6"], metrics=m, evidence=line_with("요약", "경보 받은 지"),
                       explain="이미 조치한 키의 경보예요.")
    if ev.source == "external_alert":
        taken = str(p.get("action_taken") or "none")
        if taken != "none" and K.provider_disabled(taken):
            # 7차: 제공사가 키를 꺼서 더 샐 일은 없지만 사용자가 교체하지 않았다. 그 키를 쓰던 앱이 멈추니 새 키 발급을 아침 요약에 넣는다
            m.update(action_taken=taken, used_by=(inv_keys.get(key) or {}).get("used_by") or [])
            return verdict("hold", "provider_disabled", ["R13", "R6"], metrics=m, evidence=line_with("제공사 조치", "요약"),
                           explain="제공사가 키를 꺼 도용은 멈췄지만 새 키 발급과 앱 갱신이 남았어요.")
        if taken != "none":  # 경보를 낸 도구나 사용자가 이미 조치함
            m["action_taken"] = p.get("action_taken")
            return verdict("silent", "already_resolved", ["R13", "R6"], metrics=m, evidence=line_with("제공사 조치"),
                           explain="경보에 이미 조치 기록이 있어요.")
        text = f"{p.get('tool', '')} {p.get('summary', '')}"
        if K.alert_is_exposure(p) and not K.alert_notified_user(p):  # 키 노출 경보(도구가 사용자에게 알리지 않음): 노출 경로 위험도표
            surface = K.infer_surface(text)
            scope = K.exposure_scope(surface, None)
            validity = "active" if ("유효" in text and "unknown" not in text) else "unknown"
            m.update(surface=surface, exposure_scope=scope, validity=validity)
            ev_lines = line_with("요약")
            if not key:
                if K.PLACEHOLDER.search(text):
                    return verdict("silent", "test_key", ["R3"], metrics=m, evidence=ev_lines, explain="자리표시 값이라 진짜 키가 아니에요.")
                return verdict("silent", "not_my_key", ["R3"], metrics=m, evidence=ev_lines,
                               explain="남이 올린 곳의 키이고 내 키 목록과 이어지지 않아요.")
            if scope == "public" and validity != "active":
                validity = "active" if "발견" in text or "포함" in text else validity  # 공개 노출 경보는 살아 있다고 보고 판단
                m["validity"] = validity
            d, rc, why = K.exposure_decision(scope, validity, prof.get("risk", "normal"))
            return verdict(d, rc, ["R13", "R8"], metrics=m, evidence=ev_lines, action="revoke_key" if d == "act" else None,
                           outputs=(["runbook_emergency"] if d == "act" else []), explain=why)
        opened0 = S.parse_dt(p.get("opened_at")) or now
        hours0 = max(0.0, (now - opened0).total_seconds() / 3600)
        m.update(opened_at=p.get("opened_at"), elapsed_hours=round(hours0, 1))
        if hours0 >= float(m["inaction_hours"]):  # 늦게 전달된 경보: 받은 시각부터 이미 미조치 시간을 넘김
            return verdict("act", "inaction_timeout", ["R13", "R7"], metrics=m, evidence=line_with("받은 시각") + line_with("요약"),
                           action="revoke_key", outputs=["runbook_emergency"],
                           explain=f"경보를 받고 {hours0:.1f}시간째 조치가 없어요(기준 {m['inaction_hours']}시간).")
        if hours0 >= 1.0 or (K.alert_is_exposure(p) and K.alert_notified_user(p)):
            # 경보 도구가 이미 사용자에게 알렸다(알린 지 1시간 넘음, 또는 원문에 사용자에게 메일이나 알림을 보냈다고 적힘):
            # 겹쳐 알리지 않고 미조치 시간만 잰다(7차: 방금 알린 경보도 같다)
            return verdict("silent", "timer_running", ["R13"], metrics=m, evidence=line_with("받은 시각", "요약"),
                           explain=f"경보 도구가 {hours0:.1f}시간 전에 이미 알렸고 아직 기준 {m['inaction_hours']}시간 전이에요.")
        return verdict("hold", "alert_waiting", ["R13"], metrics=m, evidence=line_with("요약") + line_with("청구"),
                       explain=f"다른 도구의 경보를 이어받았어요. {m['inaction_hours']}시간 안에 조치가 없으면 나설게요.")
    src = [x for x in payloads(ledger, "external_alert", now) if x["_item_key"] == p.get("alert_item")]
    if src and (src[0].get("action_taken") or "none") != "none":
        return verdict("silent", "already_resolved", ["R13", "R6"], metrics=m, evidence=line_with("경보 받은 지"),
                       explain="경보에 이미 조치 기록이 있어요.")
    opened = (S.parse_dt(src[0].get("opened_at")) or now) if src else now
    hours = (now - opened).total_seconds() / 3600
    m.update(opened_at=opened.isoformat(), elapsed_hours=round(hours, 1))
    if hours >= float(m["inaction_hours"]):
        return verdict("act", "inaction_timeout", ["R13", "R7"], metrics=m, evidence=line_with("경보 받은 지"),
                       action="revoke_key", outputs=["runbook_emergency"],
                       explain=f"경보를 받고 {hours:.1f}시간째 조치가 없어요(기준 {m['inaction_hours']}시간).")
    return verdict("silent", "timer_running", ["R13"], metrics=m, evidence=line_with("경보 받은 지"),
                   explain=f"경보를 받고 {hours:.1f}시간째라 아직 기준 {m['inaction_hours']}시간 전이에요.")
