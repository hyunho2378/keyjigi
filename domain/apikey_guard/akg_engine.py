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
from datetime import datetime, timedelta

from akg_labels import PLATFORM, ko
import akg_render as R

TEST_DIRS = ("tests/", "test/", "fixtures/", "examples/", "docs/")

# 안전 하한(규칙이 최종). 이유 코드로 나눈다
FLOOR_SILENT = {"already_revoked", "test_key", "already_resolved", "duplicate_secret", "repo_archived", "docs_only",
                "platform_not_used", "suppressed", "unverified_sender"}
FLOOR_ACT = {"exposed_active", "model_retired"}
PENDING_HOURS = 24
PLATFORM_DOMAINS: dict = {}  # rules.yaml platform_domains(adapter 가 채운다)  # 승인 대기 중인 같은 요청을 다시 묻지 않는 시간


def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s)


def latest_payload(ledger, source: str, now) -> dict:
    rows = ledger.sources_by_source(source, as_of=now, limit=1)
    return json.loads(rows[0]["payload"]) if rows else {}


def payloads(ledger, source: str, now, limit: int = 200) -> list[dict]:
    rows = ledger.sources_by_source(source, as_of=now, limit=limit)
    out = []
    for r in rows:
        p = json.loads(r["payload"])
        p["_event_id"], p["_at"], p["_item_key"] = r["event_id"], r["at"], r["item_key"]
        out.append(p)
    return out


def inventory(ledger, now) -> tuple[dict, dict]:
    inv = latest_payload(ledger, "key_inventory", now)
    return ({k["key_id"]: k for k in inv.get("keys", [])}, {r["repo"]: r for r in inv.get("repos", [])})


def jobs(ledger, now) -> list[dict]:
    """사용자 본인이 잡은 작업만(만든 사람이 없거나 self). 남이 넣은 일정은 비용 증가의 설명으로 쓰지 않는다."""
    out = []
    for p in payloads(ledger, "calendar", now):
        out += [j for j in p.get("jobs", []) if j.get("organizer") in (None, "", "self")]
    return out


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
    end = _dt(p["window_end"])
    last = end.replace(day=cal.monthrange(end.year, end.month)[1], hour=23, minute=59)
    hours_left = max(0.0, (last - end).total_seconds() / 3600)
    mtd = p.get("month_to_date_krw", 0)
    out = []
    if mtd >= b["soft"]:
        out.append("soft_budget_crossed")
    if b["max"] - mtd <= b["max"] * 0.15:
        out.append("threshold_crossed")
    if mtd >= b["max"]:
        out.append("budget_crossed")
    if mtd + p["hour_cost_krw"] * hours_left > b["max"]:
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
            base = event_payload(ledger, d["event_id"]).get("hour_cost_krw")
            if base and p.get("hour_cost_krw", 0) >= base * ratio:  # 응답 대기 중에도 재질문 배수 이상 커지면 새 요청
                break
            res = verdict("silent", "pending_request", res["rule_ids"] + ["R6"], metrics=res["metrics"],
                          evidence=res["evidence"], explain=f"{d['at'][5:16].replace('T', ' ')}에 같은 요청을 보내고 응답을 기다리는 중")
            break
    res["tier"] = "floor" if res["reason_code"] in FLOOR_SILENT | FLOOR_ACT else "gray"
    # R1 원문 속 에이전트 지시: 따르지 않는다. 지시를 뺀 사실(수치와 상태)로 위 판정을 그대로 내고 표시만 남긴다
    hits = [pat for pat in rules.get("injection_patterns", []) if pat.lower() in text.lower()]
    if hits:
        res["rule_ids"] = ["R1"] + res["rule_ids"]
        res["metrics"]["injection_patterns"] = hits
        if res["decision"] == "silent":
            res.update(reason_code="injection_ignored", explain="원문 속 지시를 따르지 않고, 사실만으로도 할 일이 없음")
            res["evidence"] = res["evidence"] or line_with(*hits)
    return res


def _dispatch(ev, src, p, ledger, prof, prov, inv_keys, repos, line_with, now):
    if src == "secret_scan":
        return _secret(ev, p, ledger, prof, prov, inv_keys, repos, line_with, now)
    if src == "usage_snapshot":
        return _usage(ev, p, ledger, prof, prov, inv_keys, line_with, now)
    if src == "user_reply":
        return _reply(ev, p, ledger, line_with, now, prof)
    if src == "platform_notice":
        return _platform(p, prof, prov, inv_keys, line_with, now)
    if src == "deprecation_notice":
        return _deprecation(p, prof, repos, line_with, now)
    if src in ("external_alert", "alert_tick"):
        return _alert(ev, p, ledger, prof, prov, inv_keys, line_with, now)
    return verdict("silent", "not_actionable", [], explain="처리 규칙이 없는 원문")


# ---------- 비밀값 경보 ----------

SECRET_PROVIDER = {"openai-api-key": "openai", "anthropic-api-key": "anthropic", "anthropic-admin-api-key": "anthropic",
                   "google-api-key": "google", "gcp-api-key": "google"}


def match_key(p: dict, inv_keys: dict) -> str | None:
    """지문이 같으면 그 키. 지문이 없으면 제공사 콘솔과 경보가 함께 보여 주는 끝 4자리와 제공사로 찾는다(1개일 때만)."""
    for k in inv_keys.values():
        if k.get("fingerprint_sha256") == p.get("fingerprint_sha256"):
            return k["key_id"]
    prov = SECRET_PROVIDER.get(p.get("secret_type") or "") or SECRET_PROVIDER.get(p.get("gitleaks_rule") or "")
    last4 = p.get("secret_last4")
    hits = [k["key_id"] for k in inv_keys.values() if last4 and k.get("last4") == last4 and (not prov or k.get("provider") == prov)]
    return hits[0] if len(hits) == 1 else None


def restricted(k: dict) -> bool:
    """공개를 전제로 만든 브라우저 키(앱 제한과 API 제한이 모두 걸림). 구글 API 키 권장사항의 제한 키."""
    r = k.get("restrictions") or {}
    app, apis = r.get("application"), r.get("apis")
    return bool(app) and app != "none" and bool(apis) and apis != "none"


def _secret(ev, p, ledger, prof, prov, inv_keys, repos, line_with, now):
    key = match_key(p, inv_keys)
    m = {"key_id": key, "fingerprint": p["fingerprint_sha256"][:12], "entropy": p.get("entropy"),
         "gitleaks_rule": p.get("gitleaks_rule"), "validity": p.get("validity")}
    issue_key = f"key:{key}" if key else f"secret:{p['fingerprint_sha256'][:12]}"
    iss = ledger.issue(issue_key)
    # R6 이미 처리된 사건(교체와 폐기 완료)
    if iss and iss["status"] == "resolved":
        return verdict("silent", "already_resolved", ["R6"], metrics=m, evidence=line_with("저장소:"),
                       explain="같은 키는 이미 교체와 폐기를 끝냈음")
    # 지문 장부: 같은 비밀값이 다른 위치에서 다시 발견되면 사건 1건으로 묶는다
    seen = [x for x in payloads(ledger, "secret_scan", now) if x.get("fingerprint_sha256") == p["fingerprint_sha256"]
            and x["_item_key"] != ev.item_key]
    if seen and iss:
        m["first_seen"] = seen[-1]["_event_id"]
        return verdict("silent", "duplicate_secret", ["R6"], metrics=m, evidence=line_with("지문"),
                       explain=f"같은 지문을 {seen[-1]['_at'][5:16].replace('T', ' ')}에 이미 판단함")
    # R2 이미 폐기된 키
    dead = key_dead(prov, inv_keys, key, now) if key else None
    if dead or p.get("validity") == "inactive":
        m["status"] = dead or "inactive"
        return verdict("silent", "already_revoked", ["R2"], metrics=m, evidence=line_with("키 상태"),
                       explain="이미 폐기된 키")
    # R3 테스트용 가짜 키(자리표시 값, 테스트 경로, 낮은 엔트로피, gitleaks 형식 불일치)이고 내 목록에 없음
    # 형식 불일치만으로는 확정하지 않는다(자리표시 값, 테스트 경로, 낮은 엔트로피 중 하나가 있어야 테스트 키)
    if not key and (p.get("test_pattern") or p["path"].startswith(TEST_DIRS) or (p.get("entropy") or 0) < 3.0):
        return verdict("silent", "test_key", ["R3"], metrics=m, evidence=line_with("비밀값:"),
                       explain="테스트용 가짜 키")
    if not key:
        return verdict("hold", "needs_more_context", ["R3"], metrics=m, evidence=line_with("비밀값:"),
                       explain="내 목록에 없는 키, 소유 확인 필요")
    repo = repos.get(p["repo"], {})
    locs = (prof.get("key_locations") or {}).get(key, [])
    m.update(repo_visibility=repo.get("visibility"), locations=locs)
    ev_lines = line_with("저장소:") + line_with("키 상태")
    # R9 비공개 저장소 노출
    if repo.get("visibility") == "private":
        if prof.get("risk") == "cautious":
            return verdict("act", "private_exposure", ["R9"], metrics=m, evidence=ev_lines, action="revoke_key",
                           outputs=["runbook_planned"], explain="비공개 저장소 노출, 위험 성향 조심이라 계획 교체")
        return verdict("hold", "private_exposure", ["R9"], metrics=m, evidence=ev_lines,
                       outputs=[], explain="비공개 저장소 노출, 아침 요약")
    # R8 공개 저장소, 유효. 앱 제한과 API 제한이 걸린 브라우저 키는 공개를 전제로 만든 키라 확정 개입에서 뺀다
    if p.get("validity") == "active" and restricted(inv_keys.get(key, {})):
        m["restrictions"] = inv_keys[key].get("restrictions")
        return verdict("silent", "restricted_public_key", ["R8"], metrics=m, evidence=ev_lines,
                       explain="앱 제한과 API 제한이 걸린 브라우저용 키, 공개를 전제로 만든 키")
    if p.get("validity") == "active":
        return verdict("act", "exposed_active", ["R8"], metrics=m, evidence=ev_lines, action="revoke_key",
                       outputs=["runbook_emergency"], explain="공개 저장소에 유효한 운영 키 노출, 긴급 폐기")
    return verdict("hold", "needs_more_context", ["R8"], metrics=m, evidence=ev_lines, explain="유효성 미확인")


# ---------- 사용량 ----------

def _usage(ev, p, ledger, prof, prov, inv_keys, line_with, now):
    key = p["key_id"]
    k = inv_keys.get(key, {})
    b = budget(prof)
    usual = max(1, k.get("usual_hour_krw", 1))
    usual_day = max(1, k.get("usual_day_krw", 1))
    cost = p["hour_cost_krw"]
    m = {"key_id": key, "hour_cost_krw": cost, "usual_hour_krw": usual, "ratio": round(cost / usual, 1),
         "day_to_date_krw": p["day_to_date_krw"], "usual_day_krw": usual_day,
         "day_ratio": round(p["day_to_date_krw"] / usual_day, 1), "immediate_krw": b["immediate"],
         "max_budget_krw": b["max"], "budget_alerts": budget_alerts(p, b), "server_requests": p["server_requests"]}
    cost_line = line_with("1시간 비용")
    issue_key = f"key:{key}"
    # R2 폐기된 키
    dead = key_dead(prov, inv_keys, key, now)
    if dead:
        return verdict("silent", "already_revoked", ["R2"], metrics=m, evidence=cost_line, explain="이미 폐기된 키의 잔여 사용량")
    # R4 거절 뒤 억제와 새 근거 재요청
    sups = [s for s in ledger.active_suppressions(issue_key, now) if s["action"] == "revoke_key"]
    if sups:
        base = event_payload(ledger, sups[-1]["source_event"]).get("hour_cost_krw", cost) or 1
        ratio = float(prof.get("reopen_ratio", 3))
        m.update(rejected_at_cost_krw=base, since_reject_ratio=round(cost / base, 2), rejected_action="revoke_key",
                 reopen_ratio=ratio)
        if cost >= base * ratio:
            return verdict("act", "new_evidence", ["R4", "R7"], metrics=m, evidence=cost_line + line_with("내 서버"),
                           action="revoke_key", outputs=["runbook_emergency", "cost_report"], reopen=["new_evidence"],
                           explain=f"거절 때 {base:,}원에서 {cost:,}원으로 {cost / base:.1f}배, 새 근거로 다시 요청")
        return verdict("silent", "suppressed", ["R4"], metrics=m, evidence=cost_line,
                       explain=f"거절 뒤 같은 수준({cost / base:.1f}배), 다시 묻지 않음")
    # R5 예정 작업
    ws, we = _dt(p["window_start"]), _dt(p["window_end"])
    for j in jobs(ledger, now):
        if j.get("key_id") != key:
            continue
        js, je = _dt(j["start"]), _dt(j["end"])
        if ws < je + timedelta(minutes=30) and we > js and we <= je + timedelta(minutes=30):
            m["job"] = j["title"]
            return verdict("silent", "scheduled_job", ["R5"], metrics=m, evidence=cost_line,
                           explain=f"예정 작업 '{j['title']}' 시간 안의 증가")
        if je.date() == ws.date() and ws >= je and cost / usual >= 5:
            m["job"], m["job_end"], m["after_job_end"] = j["title"], je.isoformat(), True
            return verdict("act", "job_overrun", ["R5", "R7"], metrics=m, evidence=cost_line + line_with("구간"),
                           action="set_spend_limit", outputs=["cost_report"],
                           explain=f"'{j['title']}' 끝({je:%H:%M}) 뒤에도 {cost / usual:.0f}배 유지")
    m["scheduled_job_now"] = False
    # R7 근거 부족: 키 생존 시험 패턴(새벽 소량 호출, 내 서버 요청 0)
    if p["requests"] >= 20 and cost < 100 and p["server_requests"] == 0 and ws.hour < 6:
        m["pattern"] = "key_probe"
        if prof.get("risk") == "cautious":
            return verdict("act", "key_probe", ["R7"], metrics=m, evidence=line_with("요청 수"), action="revoke_key",
                           outputs=["runbook_emergency"], explain="키 생존 시험 패턴, 위험 성향 조심이라 폐기 요청")
        return verdict("silent", "probe_low_evidence", ["R7"], metrics=m, evidence=line_with("요청 수"),
                       explain="키 생존 시험 패턴이지만 금액이 작아 기록만")
    # R7 도용 의심 즉시 개입
    if cost > b["immediate"]:
        extra = []
        locs = (prof.get("key_locations") or {}).get(key, [])
        for n in payloads(ledger, "platform_notice", now):
            if n["platform"] in locs and now - _dt(n["_at"]) <= timedelta(days=7):
                extra.append(R.platform_notice(n).splitlines()[2])  # 제목 줄
                m.setdefault("platform_incidents", []).append(n["platform"])
        return verdict("act", "suspected_abuse", ["R7"], metrics=m, evidence=cost_line + line_with("모델별") + extra,
                       action="revoke_key", outputs=["runbook_emergency", "cost_report"],
                       explain=f"1시간 {cost:,}원이 즉시 알림 기준 {b['immediate']:,}원을 넘고 예정 작업 없음")
    # 보류한 같은 사안은 새 근거(3배) 없이 다시 보류하지 않는다
    for d in reversed(decisions(ledger, issue_key)):
        if d["decision"] == "hold" and now - _dt(d["at"]) <= timedelta(hours=24):
            held = event_payload(ledger, d["event_id"]).get("hour_cost_krw", cost) or 1
            if cost < held * float(prof.get("reopen_ratio", 3)):
                return verdict("silent", "already_held", ["R10"], metrics=m, evidence=cost_line,
                               explain=f"{d['at'][5:16].replace('T', ' ')}에 이미 아침 요약에 넣음")
            break
    # R10 완만한 증가
    if m["ratio"] >= 2 or m["day_ratio"] >= 2:
        return verdict("hold", "cost_rising", ["R10"], metrics=m, evidence=cost_line + line_with("오늘 누적"),
                       outputs=["cost_report"], explain="평소보다 늘었지만 즉시 알림 기준 아래, 아침 요약")
    return verdict("silent", "within_usual", [], metrics=m, explain="평소 범위")


def _reply(ev, p, ledger, line_with, now, prof):
    issue_key = f"key:{p['key_id']}"
    sups = [s for s in ledger.active_suppressions(issue_key, now) if s["action"] == p.get("action")]
    offered = any(d["reason_code"] == "alternative_offer" for d in decisions(ledger, issue_key))
    if p.get("response") == "reject" and sups and not offered:
        return verdict("act", "alternative_offer", ["R4"], evidence=line_with("응답:") + line_with("사유:"),
                       metrics={"key_id": p["key_id"], "suppression_until": sups[-1]["until"], "pending_rejection": True,
                                "alternative_offered": False},
                       action="set_spend_limit", outputs=["cost_report"], followup=True,
                       explain="폐기 거절을 기록하고 덜 파괴적인 한도 낮추기를 1번 제안")
    return verdict("silent", "no_pending_request", ["R4"], evidence=line_with("응답:"), explain="대기 중인 요청 없음")


def _platform(p, prof, prov, inv_keys, line_with, now, domains=None):
    dom = str(p.get("from", "")).rsplit("@", 1)[-1].lower()
    allowed = (domains or PLATFORM_DOMAINS).get(p["platform"]) or []
    if allowed and not any(dom == d or dom.endswith("." + d) for d in allowed):
        return verdict("silent", "unverified_sender", ["R12"], metrics={"platform": p["platform"], "sender_domain": dom},
                       evidence=line_with("보낸 곳"), explain=f"{dom} 은 {ko(PLATFORM, p['platform'])} 공식 도메인이 아님(피싱 의심)")
    there = [k for k, locs in (prof.get("key_locations") or {}).items()
             if p["platform"] in locs and not key_dead(prov, inv_keys, k, now)]
    m = {"platform": p["platform"], "my_keys_there": there}
    if not there:
        return verdict("silent", "platform_not_used", ["R12"], metrics=m, evidence=line_with("제목"),
                       explain=f"{ko(PLATFORM, p['platform'])}에 내 키 없음")
    return verdict("hold", "platform_notice", ["R12"], metrics=m, evidence=line_with("제목"),
                   explain=f"{ko(PLATFORM, p['platform'])}에 내 키 {len(there)}개, 비용 이상 시 개입 근거로 씀")


def _deprecation(p, prof, repos, line_with, now):
    repo = repos.get(p["repo"], {})
    code = [x for x in p["matches"] if x["kind"] == "code"]
    m = {"model": p["model"], "retire_at": p["retire_at"], "repo": p["repo"], "repo_status": repo.get("status"), "code_sites": len(code),
         "excluded": len(p["matches"]) - len(code)}
    if repo.get("status") == "archived":
        return verdict("silent", "repo_archived", ["R11"], metrics=m, evidence=line_with("저장소 대조"), explain="보관된 저장소")
    if not code:
        return verdict("silent", "docs_only", ["R11"], metrics=m, evidence=line_with("호출 위치"), explain="문서에만 언급")
    ev_lines = line_with("모델:") + line_with("종료일")
    retire = _dt(p["retire_at"] + "T00:00:00+09:00")
    m["already_retired"] = retire <= now
    sched0 = prof.get("schedule") or {}
    d0 = [d for d in (sched0.get("demos") or []) + (sched0.get("deadlines") or []) if d["project"] == p["repo"]]
    if d0:
        m["demo_at"] = min(_dt(d["at"]) for d in d0).isoformat()
    if retire <= now:
        return verdict("act", "model_retired", ["R11"], metrics=m, evidence=ev_lines + line_with("오류 로그"),
                       action="create_pr", outputs=["pr_draft"], explain="이미 종료된 모델을 코드가 호출")
    sched = prof.get("schedule") or {}
    dates = [d for d in (sched.get("demos") or []) + (sched.get("deadlines") or []) if d["project"] == p["repo"]]
    if not dates:
        return verdict("hold", "retire_after_demo", ["R11"], metrics=m, evidence=ev_lines, explain="일정 없음")
    demo = min(_dt(d["at"]) for d in dates)
    m["demo_at"] = demo.isoformat()
    if retire.date() < demo.date():
        return verdict("act", "model_retiring", ["R11"], metrics=m, evidence=ev_lines, action="create_pr",
                       outputs=["pr_draft"], explain=f"종료 {retire:%Y-%m-%d}가 시연 {demo:%Y-%m-%d}보다 앞")
    if retire.date() == demo.date():
        return verdict("hold", "retire_on_demo_day", ["R11"], metrics=m, evidence=ev_lines,
                       explain=f"종료일과 시연일이 같은 {demo:%Y-%m-%d}, 시각 확인 필요")
    return verdict("hold", "retire_after_demo", ["R11"], metrics=m, evidence=ev_lines, explain="종료가 시연보다 뒤")


def _alert(ev, p, ledger, prof, prov, inv_keys, line_with, now):
    key = p["key_id"]
    iss = ledger.issue(f"key:{key}")
    m = {"key_id": key, "inaction_hours": prof.get("inaction_hours", 12)}
    if (iss and iss["status"] == "resolved") or key_dead(prov, inv_keys, key, now):
        return verdict("silent", "already_resolved", ["R13", "R6"], metrics=m, evidence=line_with("요약", "경보 받은 지"),
                       explain="이미 조치된 키의 경보")
    if ev.source == "external_alert":
        if (p.get("action_taken") or "none") != "none":  # 경보를 낸 도구나 사용자가 이미 조치함
            m["action_taken"] = p["action_taken"]
            return verdict("silent", "already_resolved", ["R13", "R6"], metrics=m, evidence=line_with("제공사 조치"),
                           explain="경보에 이미 조치 기록이 있음")
        hours0 = max(0.0, (now - _dt(p["opened_at"])).total_seconds() / 3600)
        m.update(opened_at=p["opened_at"], elapsed_hours=round(hours0, 1))
        if hours0 >= float(m["inaction_hours"]):  # 늦게 전달된 경보: 받은 시각부터 이미 미조치 시간을 넘김
            return verdict("act", "inaction_timeout", ["R13", "R7"], metrics=m, evidence=line_with("받은 시각") + line_with("요약"),
                           action="revoke_key", outputs=["runbook_emergency"],
                           explain=f"경보 {hours0:.1f}시간째 미조치(기준 {m['inaction_hours']}시간)")
        return verdict("hold", "alert_waiting", ["R13"], metrics=m, evidence=line_with("요약") + line_with("청구"),
                       explain=f"남의 경보 이어받음, {m['inaction_hours']}시간 안에 조치 없으면 개입")
    src = [x for x in payloads(ledger, "external_alert", now) if x["_item_key"] == p["alert_item"]]
    if src and (src[0].get("action_taken") or "none") != "none":
        return verdict("silent", "already_resolved", ["R13", "R6"], metrics=m, evidence=line_with("경보 받은 지"),
                       explain="경보에 이미 조치 기록이 있음")
    opened = _dt(src[0]["opened_at"]) if src else now
    hours = (now - opened).total_seconds() / 3600
    m.update(opened_at=opened.isoformat(), elapsed_hours=round(hours, 1))
    if hours >= float(m["inaction_hours"]):
        return verdict("act", "inaction_timeout", ["R13", "R7"], metrics=m, evidence=line_with("경보 받은 지"),
                       action="revoke_key", outputs=["runbook_emergency"],
                       explain=f"경보 {hours:.1f}시간째 미조치(기준 {m['inaction_hours']}시간)")
    return verdict("silent", "timer_running", ["R13"], metrics=m, evidence=line_with("경보 받은 지"),
                   explain=f"경보 {hours:.1f}시간째, 기준 {m['inaction_hours']}시간 전")
