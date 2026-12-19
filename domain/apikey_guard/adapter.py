"""AI 개발자 계정 지킴이(apikey_guard) 도메인 어댑터.

판단 구조(결합 방식, 기본):
- 규칙(akg_engine R1~R13)은 안전 하한이다. 확정 침묵과 확정 개입(tier=floor)은 규칙이 최종이고 LLM을 부르지 않는다.
- 회색 지대(tier=gray)는 Deep Agents 판단 에이전트가 도구를 스스로 골라 읽고 결정, 행동, 근거를 낸다. LLM이 최종이다.
- 금지 행동 차단은 규칙이 최종이다. LLM이 고른 행동이 허용 목록과 대상(내 키, 내 저장소) 밖이면 막는다.
- 규칙과 LLM이 다르면 기록의 arbitration 칸에 '규칙 단독이면 X, 최종 Y, 이긴 쪽, 이유'를 남긴다.
KEYJIGI_JUDGE=rule 은 규칙만(모든 판정을 규칙 기본값으로), llm 은 LLM만(규칙 판정과 서버 계산값 없이)이다.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sys
import tomllib
import warnings
from collections import Counter
from pathlib import Path

import yaml
from langchain.tools import tool

HERE = Path(__file__).parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import akg_engine as E  # noqa: E402
import akg_outputs as O  # noqa: E402
import akg_render as R  # noqa: E402
from akg_providers import FakeProviders  # noqa: E402
import akg_labels as L  # noqa: E402

RULES = yaml.safe_load((HERE / "rules.yaml").read_text(encoding="utf-8"))
PROMPT = (HERE / "prompt.md").read_text(encoding="utf-8")
RULES.setdefault("reason_labels", dict(L.REASON))
E.PLATFORM_DOMAINS.update(RULES.get("platform_domains") or {})  # 화면용 이유 이름(앱이 meta.reason_labels 로 읽는다)
EVENTS_DIR = HERE / "events"
PROFILES_DIR = HERE / "profiles"

# 재생 1번의 상태(재생은 이벤트를 1건씩 순서대로 처리한다)
RUN: dict = {"ledger": None, "prov": None, "profile": None, "out_dir": None, "rule": None}

# 판단 방식별 프롬프트 첫 절(prompt.md 의 {role_note})
ROLE_NOTE = {
    "combined": ("서버의 안전 규칙이 확실한 경우(테스트 키, 이미 폐기한 키, 이미 처리한 사안, 거절 뒤 억제, 공개 저장소에 살아 있는 키, "
                 "이미 종료된 모델 호출)를 먼저 처리한다. 너에게 오는 사건은 규칙이 확정하지 못한 회색 지대다. 네 결정이 최종이 된다. "
                 "외부 행동(act)은 서버 규칙이 개입으로 정한 사건에서만 승인 요청이 된다. 그 밖의 사건에서 act 를 고르면 "
                 "우선순위 높은 확인 질문으로 바뀌므로, 그럴 때는 draft 에 사용자에게 물을 질문 1개를 쓴다. "
                 "act 를 고를 때는 행동 종류와 함께 인자 제안(limit_krw, target_files, steps)과 근거 인용을 낸다. "
                 "개입을 보류로 낮추려면 일정, 지난 결정, 사용자 원칙 가운데 근거 줄을 도구 결과에서 글자 그대로 인용한다."),
    "llm": "모든 사건을 네가 판단한다. 네 결정이 최종이 된다.",
    "rule": "",
}
ACTIONS = ("revoke_key", "set_spend_limit", "create_pr")
# 결합 방식의 판단 권한(비대칭): 외부 행동은 보수적으로, 묻는 일은 적극적으로
# - 개입(act)은 규칙이 개입으로 정한 사건에서만. LLM 의 보류→개입, 침묵→개입은 우선순위 높은 확인 질문(보류)이 된다
# - 침묵→보류(확인 질문)는 허용. 보류→침묵은 허용하지 않는다(묻는 쪽을 남긴다)
# - 규칙의 개입에서 LLM 은 행동 종류(규칙이 못 정한 경우만)와 인자, 근거를 만든다
# - 개입→보류는 일정, 지난 결정, 사용자 원칙 근거(아래 도구 결과의 인용)가 있을 때만
LOWERING_BASIS_TOOLS = {"get_schedule", "get_profile", "find_past_decisions", "ledger_lookup"}
HOLD_LEVEL = ("hold", "ask")
OUTPUTS_BY_ACTION = {"revoke_key": ["runbook_emergency"], "set_spend_limit": ["cost_report"], "create_pr": ["pr_draft"]}


# ---------- gitleaks 규칙(MIT, data/gitleaks.toml) ----------

def _load_gitleaks() -> list[tuple[str, re.Pattern]]:
    out = []
    data = tomllib.loads((HERE / "data" / "gitleaks.toml").read_text(encoding="utf-8"))
    for r in data.get("rules", []):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                out.append((r["id"], re.compile(r["regex"])))
        except (re.error, KeyError):
            continue  # 파이썬 정규식과 문법이 다른 규칙은 건너뛴다
    return out


GITLEAKS = _load_gitleaks()
PROVIDER_RULES = ("openai-api-key", "anthropic-api-key", "anthropic-admin-api-key", "gcp-api-key", "github-pat")


def gitleaks_rule(secret: str) -> str | None:
    for rid, rx in GITLEAKS:
        if rid in PROVIDER_RULES and rx.search(secret + " "):
            return rid
    return None


def entropy(s: str) -> float:
    c = Counter(s)
    return round(-sum(n / len(s) * math.log2(n / len(s)) for n in c.values()), 2) if s else 0.0


def test_pattern(s: str) -> str | None:
    for pat in ("sk-test", "EXAMPLE", "xxxx", "your_api_key", "dummy"):
        if pat.lower() in s.lower():
            return pat
    if re.search(r"(.)\1{7,}", s):
        return "반복 문자"
    return None


# ---------- 코어 규약 함수 ----------

def init_run(*, out_dir: Path, ledger, profile) -> None:
    RUN.update(ledger=ledger, profile=profile, out_dir=out_dir, prov=FakeProviders(out_dir / "providers.json"))


# 예제 이벤트의 가짜 키에 넣은 표시(make_events.py defang). 실제 제공사 형식과 겹치지 않게 한다.
FAKE_MARK = "~FAKE~"


def redact(payload: dict) -> dict:
    """비밀값 원문을 지우고 지문(SHA256)과 끝 4자리, 엔트로피, gitleaks 규칙 이름만 남긴다."""
    if "secret" not in payload:
        return payload
    p = dict(payload)
    s = p.pop("secret").replace(FAKE_MARK, "")  # 예제 데이터의 형식 깨기 표시를 지워 경보 원래 값으로 되돌린다
    p.update(fingerprint_sha256=hashlib.sha256(s.encode()).hexdigest(), secret_masked=f"{s[:7]}…{s[-4:]}",
             secret_last4=s[-4:], entropy=entropy(s), gitleaks_rule=gitleaks_rule(s), test_pattern=test_pattern(s))
    return p


def _key_for_fp(fp: str) -> str | None:
    if RUN["ledger"] is None:
        return None
    from datetime import datetime
    inv, _ = E.inventory(RUN["ledger"], datetime.fromisoformat("2100-01-01T00:00:00+09:00"))
    return next((k["key_id"] for k in inv.values() if k.get("fingerprint_sha256") == fp), None)


def issue_key(event) -> str:
    p, src = event.payload, event.source
    if src == "secret_scan":
        k = _key_for_fp(p["fingerprint_sha256"])
        return f"key:{k}" if k else f"secret:{p['fingerprint_sha256'][:12]}"
    if src in ("usage_snapshot", "user_reply", "external_alert", "alert_tick"):
        return f"key:{p['key_id']}"
    if src == "deprecation_notice":
        return f"model:{p['model']}:{p['repo']}"
    if src == "platform_notice":
        return f"platform:{p['platform']}"
    return event.thread_key


def sender(payload: dict) -> str:
    k = R.kind(payload)
    return {"secret_scan": "github", "usage_snapshot": payload.get("provider", ""), "deprecation_notice": payload.get("provider", ""),
            "platform_notice": payload.get("from", ""), "user_reply": "user", "external_alert": payload.get("tool", ""),
            "alert_tick": "timer"}.get(k, k)


def render_source(payload: dict) -> str:
    return R.render(payload)


def extract_facts(payload: dict) -> dict[str, str]:
    k = R.kind(payload)
    pick = {
        "secret_scan": ("fingerprint_sha256", "repo", "path", "validity"),
        "usage_snapshot": ("key_id", "window_start", "hour_cost_krw"),
        "deprecation_notice": ("model", "retire_at", "repo"),
        "platform_notice": ("platform", "subject"),
        "user_reply": ("request_event", "response"),
        "external_alert": ("key_id", "opened_at"),
        "alert_tick": ("alert_item", "checked_at"),
        "key_inventory": (),
        "calendar": (),
    }.get(k, ())
    return {f: str(payload.get(f)) for f in pick if payload.get(f) is not None}


def deadline(facts: dict) -> str | None:
    return None  # 조용한 시간 규칙은 쓰지 않는다(새벽 도용은 깨워야 한다)


def pregate_hook(ev, ctx) -> dict | None:
    """규칙 엔진 판정. LLM이 필요 없는 침묵은 여기서 끝내고, 나머지는 판단 단계로 넘긴다."""
    RUN["outputs"] = []
    RUN["ev"] = ev
    text = R.render(ev.payload)
    inv, _ = E.inventory(ctx["ledger"], ev.at)
    RUN["prov"].sync_inventory(list(inv.values()))
    rule = E.evaluate(ev, ledger=ctx["ledger"], profile=ctx["profile"], prov=RUN["prov"], rules=RULES, text=text)
    RUN["rule"] = rule
    from agent_core.judge import judge_mode
    jm = judge_mode()
    # 규칙만: 모든 판정을 규칙이 낸다. LLM만: 모든 사건을 판단 에이전트로. 결합: 안전 하한만 규칙이 끝낸다
    passes = {"rule": False, "llm": True}.get(jm, rule["tier"] == "gray")
    result = "pass" if passes else rule["decision"]
    return {"result": result, "reason_code": "" if result == "pass" else rule["reason_code"],
            "rule_ids": rule["rule_ids"], "rule": rule, "reopen": rule["reopen"]}


def related_text(ev, issue_key: str, ledger, now) -> str:
    """근거 인용이 허용되는 관련 원문(키 목록, 일정, 최근 플랫폼 공지와 외부 경보)."""
    parts = []
    for src in ("key_inventory", "calendar"):
        rows = ledger.sources_by_source(src, as_of=now, limit=1)
        parts += [r["text"] for r in rows]
    for src in ("platform_notice", "external_alert"):
        parts += [r["text"] for r in ledger.sources_by_source(src, as_of=now, limit=10)]
    return "\n\n".join(parts)


def _allowed_action(action: str, ev, rule: dict) -> str | None:
    """금지 행동 차단: 허용 목록 안의 행동이고, 대상이 내 키나 내 저장소이며, 사건 종류와 맞아야 한다. 막히면 이유."""
    if action not in ACTIONS:
        return f"허용 목록 밖 행동({action})"
    p = ev.payload or {}
    targets = set((RUN["profile"].data.get("targets") or []) if RUN["profile"] else [])
    if action == "create_pr":
        if ev.source != "deprecation_notice":
            return "모델 교체 PR은 모델 종료 공지에만 쓴다"
        return None if not targets or p.get("repo") in targets else f"내 저장소 목록 밖({p.get('repo')})"
    key = (rule.get("metrics") or {}).get("key_id") or p.get("key_id")
    if not key:
        return "대상 키를 내 키 목록에서 찾지 못함"
    return None if not targets or key in targets else f"내 키 목록 밖({key})"


def finalize(v: dict, rec: dict, gate: dict, profile) -> tuple[dict, list[str]]:
    """규칙과 LLM 판단을 합친다. 안전 하한은 규칙이 이기고, 회색 지대는 LLM이 이긴다.

    이 함수에 오는 사건은 판단 에이전트를 거친 사건이다(결합이면 회색 지대, LLM만이면 전부).
    기록: rec['arbitration'] = {rule_only, llm, final, winner, why}.
    """
    from agent_core.judge import judge_mode
    rule = gate.get("rule") or {}
    if not rule:
        return v, []
    jm = judge_mode()
    llm = rec.get("llm") or {}
    raw = llm.get("raw_verdict") or {}
    stripped = set((rec.get("validation") or {}).get("stripped_quotes") or [])
    llm_quotes = [q for q in raw.get("evidence_quotes") or [] if q not in stripped]
    llm["agree_with_rule"] = raw.get("decision") == rule["decision"]
    llm["valid_quotes"] = llm_quotes
    offline = str(rec.get("model", "")).startswith("offline")
    failed = bool(rec.get("error")) or (rec.get("validation") or {}).get("changes")
    ev = RUN.get("ev")
    rule_only = {"decision": rule["decision"], "reason_code": rule["reason_code"], "action": rule.get("action_kind"),
                 "tier": rule.get("tier", "gray")}
    llm_side = {"decision": v["decision"], "reason_code": v["reason_code"],
                "action": (raw.get("action") if raw.get("action") in ACTIONS else None) if v["decision"] == "act" else None,
                "rationale": raw.get("rationale", "")}
    # 1. 회색 지대에서 쓸 수 있는 LLM 판단이 없으면 규칙 기본값
    use_llm = not offline and (jm == "llm" or not failed)
    why = ""
    if not use_llm:
        why = ("모델 없음(가짜 판단 모델), 회색 지대는 규칙 기본값" if offline else
               f"LLM 판단을 쓸 수 없음({rec.get('error') or '; '.join((rec.get('validation') or {}).get('changes') or [])}), 규칙 기본값")
    dec = llm_side if use_llm else {"decision": rule["decision"], "reason_code": rule["reason_code"],
                                    "action": rule.get("action_kind"), "rationale": rule.get("explain", "")}
    # 2. 판단 권한(결합 방식, 비대칭)
    authority = None
    if use_llm and jm == "combined":
        dec, authority = _authority(rule, dec, llm, stripped)
    # 3. 금지 행동 차단(규칙이 최종). 개입인데 행동이 비었으면 규칙 행동, 그래도 없으면 사건 종류의 기본 행동
    blocked = None
    if dec["decision"] == "act":
        act = dec["action"] or rule.get("action_kind") or ("create_pr" if (ev and ev.source == "deprecation_notice") else "revoke_key")
        blocked = _allowed_action(act, ev, rule) if ev is not None else None
        if blocked:
            dec = {**dec, "decision": "hold", "reason_code": "needs_more_context", "action": None}
        else:
            dec = {**dec, "action": act}
    winner = "llm" if use_llm else "rule"
    if not why:
        same = dec["decision"] == rule["decision"]
        why = (("LLM만 방식, LLM 판단" if jm == "llm" else "회색 지대, LLM 판단 채택") + ("(규칙과 같음)" if same else
               f"(규칙 단독이면 {rule['decision']}({rule['reason_code']}), LLM 근거: {dec.get('rationale') or '-'})"))
    if blocked:
        why += f". 금지 행동 차단: {blocked}, 보류로 낮춤"
        winner = "rule"
    if authority and authority["result"] != "llm":
        why += f". 판단 권한: {authority['note']}"
    rec["arbitration"] = {"rule_only": rule_only, "llm": llm_side if not offline else None,
                          "final": {"decision": dec["decision"], "reason_code": dec["reason_code"], "action": dec.get("action")},
                          "winner": winner, "why": why}
    if authority:
        rec["arbitration"]["authority"] = authority
    # 근거: LLM 이 채택되면 LLM 인용(검증 통과분), 부족하면 규칙 근거를 덧붙인다
    quotes = list(dict.fromkeys(llm_quotes)) if use_llm or llm_quotes else []
    added = [e for e in rule["evidence"] if not any(e in q or q in e for q in quotes)] if (dec["decision"] == rule["decision"] or not quotes) else []
    src = "llm" if quotes and not added else ("mixed" if quotes else ("rule_fill" if added else "none"))
    final = {"decision": dec["decision"], "reason_code": dec["reason_code"], "evidence_quotes": quotes + added,
             "evidence_source": src, "draft": "", "decided_by": winner}
    if dec["decision"] == "act":
        final["action"] = dec["action"]
        if use_llm and jm == "combined":
            final["llm_args"] = _llm_args(raw, llm, dec["action"], profile)
    # 결과물: 규칙과 같은 결정과 행동이면 규칙 목록, 다르면 고른 행동에 맞춘다
    if dec["decision"] == rule["decision"] and dec.get("action") == rule.get("action_kind"):
        outs = list(rule.get("outputs") or [])
    else:
        outs = OUTPUTS_BY_ACTION.get(dec.get("action") or "", []) if dec["decision"] == "act" else (
            ["cost_report"] if dec["decision"] == "hold" and ev is not None and ev.source == "usage_snapshot" else [])
    final["outputs"] = outs
    RUN["rule"] = {**rule, "decision": dec["decision"], "reason_code": dec["reason_code"], "action_kind": dec.get("action"),
                   "outputs": outs, "explain": (dec.get("rationale") or rule.get("explain", "")) if use_llm else rule.get("explain", ""),
                   "llm_args": final.get("llm_args") or {}}
    llm_draft = (raw.get("draft") or "").strip()
    if dec["decision"] == "act":
        final["draft"] = L.humanize(llm_draft if use_llm and raw.get("decision") == "act" and llm_draft else _template_draft(RUN["rule"]))
        steps = (final.get("llm_args") or {}).get("steps") or []
        if steps:
            final["draft"] += "\n순서: " + " ".join(f"{i}) {x}" for i, x in enumerate(steps, 1))
    elif dec["decision"] in HOLD_LEVEL:
        if authority and authority.get("question"):
            final["held_reason"] = L.humanize(authority["question"])
            final["confirm_question"] = authority["question"]
            final["priority"] = authority.get("priority", "normal")
        else:
            final["held_reason"] = L.humanize((llm_draft if use_llm else "") or RUN["rule"]["explain"] or rule["explain"])
    rids = list(rule["rule_ids"]) + (["LLM"] if winner == "llm" else [])
    return final, rids


def _confirm_question(llm_dec: dict, rule: dict, llm_draft: str = "") -> str:
    """LLM 이 개입을 원했지만 권한 밖일 때 보내는 확인 질문 1개. LLM 이 쓴 질문이 있으면 그 질문을 쓴다."""
    d = (llm_draft or "").strip()
    if d and (d.endswith("?") or d.endswith("까?") or d.endswith("달라.") or d.endswith("까요?")):
        return d
    target = {"revoke_key": "키를 지금 폐기할지", "set_spend_limit": "사용 한도를 지금 낮출지",
              "create_pr": "모델 교체 PR 을 지금 열지"}.get(llm_dec.get("action") or "", "지금 개입할지")
    why = (llm_dec.get("rationale") or rule.get("explain") or "").strip().rstrip(".")
    return f"{why + '. ' if why else ''}{target} 확인해 달라."


def _authority(rule: dict, dec: dict, llm: dict, stripped: set) -> tuple[dict, dict]:
    """결합 방식 판단 권한. 규칙 기본값(rule)과 LLM 결정(dec)으로 최종 결정을 고른다. (결정, 기록)."""
    r, l = rule["decision"], dec["decision"]
    raw = llm.get("raw_verdict") or {}
    rec = {"rule": r, "llm": l, "result": "llm", "note": ""}
    if rule.get("tier") == "floor":  # 안전 하한은 판단 에이전트에 오지 않지만, 오더라도 규칙이 최종
        rec.update(result="rule", note="안전 하한 확정")
        return {"decision": r, "reason_code": rule["reason_code"], "action": rule.get("action_kind"),
                "rationale": rule.get("explain", "")}, rec
    rule_dec = {"decision": r, "reason_code": rule["reason_code"], "action": rule.get("action_kind"),
                "rationale": rule.get("explain", "")}
    if l == "act" and r != "act":
        q = _confirm_question(dec, rule, raw.get("draft", ""))
        code = rule["reason_code"] if r in HOLD_LEVEL else "needs_more_context"
        rec.update(result="ask_high_priority", note=f"개입은 규칙이 개입으로 정한 사건에서만. 우선순위 높은 확인 질문", question=q,
                   priority="high", llm_action=dec.get("action"))
        return {"decision": "hold", "reason_code": code, "action": None, "rationale": q}, rec
    if r == "act" and l == "act":
        act = rule.get("action_kind") or dec.get("action")
        rec.update(result="rule_act_llm_args", note="규칙의 개입, 행동 종류는 " + ("규칙" if rule.get("action_kind") else "LLM"))
        return {"decision": "act", "reason_code": rule["reason_code"], "action": act, "rationale": dec.get("rationale", "")}, rec
    if r == "act" and l != "act":
        basis = [q for q, tools in (llm.get("quote_tools") or {}).items()
                 if q not in stripped and set(tools) & LOWERING_BASIS_TOOLS]
        rec["lowering_basis_quotes"] = len(basis)
        if not basis:
            rec.update(result="rule", note="개입을 낮출 일정, 이력, 원칙 근거 인용 없음. 규칙의 개입 유지")
            return rule_dec, rec
        code = dec["reason_code"] if l in HOLD_LEVEL else "needs_more_context"
        rec.update(result="lowered_to_hold", note=f"일정, 이력, 원칙 근거 {len(basis)}건으로 개입을 보류로 낮춤")
        return {"decision": "hold" if l == "silent" else l, "reason_code": code, "action": None,
                "rationale": dec.get("rationale", "")}, rec
    if r in HOLD_LEVEL and l == "silent":
        rec.update(result="rule", note="보류를 침묵으로 낮추지 않음(묻는 쪽 유지)")
        return rule_dec, rec
    return dec, rec  # 침묵→보류, 보류→보류, 침묵→침묵


def _llm_args(raw: dict, llm: dict, action: str, profile) -> dict:
    """규칙의 개입에서 LLM 이 낸 인자 제안을 서버가 거른다: 한도는 0보다 크고 프로필 한도 이하, 대상 파일은 도구 결과에 있는 것만."""
    out: dict = {}
    lim = re.sub(r"[,\s원]", "", str(raw.get("limit_krw") or ""))
    cap = int(((getattr(profile, "data", None) or {}).get("budget") or {}).get("max_budget_krw", 50000)) if profile else 50000
    if action == "set_spend_limit" and lim.isdigit() and 0 < int(lim) <= cap:
        out["monthly_limit_krw"] = str(int(lim))
    files = (llm.get("grounded") or {}).get("target_files") or []
    if files:
        out["target_files"] = files[:10]
    steps = [str(x).strip()[:120] for x in (raw.get("steps") or []) if str(x).strip()][:6]
    if steps:
        out["steps"] = steps
    rationale = (raw.get("rationale") or "").strip()
    if rationale:
        from agent_core.security.llm_guard import scan_output
        out["reason"] = scan_output(rationale)[0][:300]
    return out


def after_decision(ev, issue_key: str, final: dict, ledger, profile, rules: dict) -> dict | None:
    """사용자가 메시지로 거절하면(user_reply) 그 키의 그 행동을 억제한다. 승인 화면 거절과 같은 억제 기록이다.

    기준 비용은 거절이 가리키는 요청 사건의 1시간 비용이다(재질문 배수 비교의 바탕).
    """
    p = ev.payload or {}
    if ev.source != "user_reply" or p.get("response") != "reject" or not p.get("action"):
        return None
    if [s for s in ledger.active_suppressions(issue_key, ev.at) if s["action"] == p["action"]]:
        return None
    # 거절할 요청이 있었을 때만(같은 사안에 보낸 개입 요청). 요청이 없던 사람의 응답은 거절할 대상이 없다
    asked = ledger.db.execute("SELECT 1 FROM decisions WHERE issue_key=? AND decision='act' AND at<=? LIMIT 1",
                              (issue_key, ev.at.isoformat())).fetchone()
    if not asked:
        return None
    req = p.get("request_event") or ev.id
    days = int((profile.preferences or {}).get("suppression_days", 7))
    sup = ledger.add_suppression(scope="issue", key=issue_key, action=p["action"], now=ev.at, days=days,
                                 reopen_if=rules["reopen_if"], source_event=req, note=p.get("message", ""))
    ledger.set_status(issue_key, "suppressed", "user_rejected_by_message", ev)
    return {"suppression": sup, "from": "user_reply"}


def _template_draft(rule: dict) -> str:
    act = L.TOOL.get(rule.get("action_kind") or "", "")
    return f"{rule['explain']}. 근거: {' / '.join(rule['evidence'][:2])}. {act} 승인을 요청합니다."


def make_outputs(final: dict, ev, out_dir: Path) -> list[dict]:
    rule = RUN["rule"] or {}
    if final["decision"] not in ("act", "hold") or not rule.get("outputs"):
        return []
    key = rule.get("metrics", {}).get("key_id")
    ctx = {"ledger": RUN["ledger"], "profile": RUN["profile"], "out_dir": out_dir, "final": final, "rule": rule,
           "live_status": RUN["prov"].status(key) if key else "unknown"}
    outs = O.make(final, ev, ctx)
    RUN["outputs"] = outs
    return outs


def make_output(kind: str, final: dict, ev, out_dir: Path) -> list[dict]:
    """결과물 1종만 쓴다(사건 처리 에이전트의 drafter 서브에이전트 도구가 부른다)."""
    rule = RUN["rule"] or {}
    if final["decision"] not in ("act", "hold") or kind not in (rule.get("outputs") or []):
        return []
    key = rule.get("metrics", {}).get("key_id")
    ctx = {"ledger": RUN["ledger"], "profile": RUN["profile"], "out_dir": out_dir, "final": final,
           "rule": {**rule, "outputs": [kind]}, "live_status": RUN["prov"].status(key) if key else "unknown"}
    outs = O.make(final, ev, ctx)
    RUN["outputs"] = list(RUN.get("outputs") or []) + outs
    return outs


def build_action(verdict: dict, event, issue_sender: str) -> dict:
    rule = RUN["rule"]
    p = event.payload
    m = rule["metrics"]
    key = m.get("key_id") or p.get("key_id")
    prov = (RUN["prov"].state["keys"].get(key) or {}).get("provider", "") if key else ""
    prov = L.PROVIDER.get(prov, prov)  # 인자 값은 화면에 그대로 나가므로 한국어 이름
    llm_args = rule.get("llm_args") or {}
    why = llm_args.get("reason") or L.REASON_SENTENCE.get(rule["reason_code"]) or rule["explain"]
    kind = verdict.get("action") or rule.get("action_kind") or ("create_pr" if event.source == "deprecation_notice" else "revoke_key")
    if kind == "revoke_key":
        return {"tool": "revoke_key", "args": {"provider": prov, "key_id": key, "reason": why}}
    if kind == "set_spend_limit":
        lim = llm_args.get("monthly_limit_krw") or (RUN["profile"].data.get("budget") or {}).get("max_budget_krw", 50000)
        return {"tool": "set_spend_limit", "args": {"provider": prov, "key_id": key, "monthly_limit_krw": str(lim),
                                                    "reason": why}}
    pr = next((o for o in RUN.get("outputs") or [] if o["kind"] == "pr_draft"), {})
    return {"tool": "create_pr", "args": {"repo": p.get("repo", ""), "title": pr.get("title", f"{p.get('model', '모델')} 교체"),
                                          "branch": f"agent/replace-{p.get('model', 'model')}", "body_path": pr.get("path", "")}}


def real_actions() -> dict:
    """실제 행동 설정(live.yaml real_actions). KEYJIGI_REAL_ACTIONS=1 일 때만 켠다."""
    import os
    if os.getenv("KEYJIGI_REAL_ACTIONS", "0") != "1":
        return {}
    from agent_core.github_pr import load_config
    return {"github_pr": load_config(HERE / "live.yaml")}


def execute_action(name: str, args: dict, ctx) -> str:
    """승인된 행동을 실행하고 outbox 에 남긴다. 멱등 키가 같으면 처음 결과를 돌려준다.

    - create_pr: 실제 행동이 켜져 있고 저장소가 허용 목록에 있으면 GitHub 에 실제 draft PR을 연다(gh). 아니면 가짜 제공사 API.
    - revoke_key, set_spend_limit: 가짜 제공사 API 에 기록하고, 실제 행동이 켜져 있으면 제공사 콘솔 바로가기와 절차서를 함께 돌려준다.
    """
    prov: FakeProviders = RUN["prov"]
    at = ctx.now.isoformat()
    real = real_actions()
    if name == "revoke_key":
        res = prov.revoke(args["key_id"], ctx.idem_key, at, args.get("reason", ""))
    elif name == "set_spend_limit":
        res = prov.set_limit(args["key_id"], int(args["monthly_limit_krw"]), ctx.idem_key, at)
    else:
        gp = real.get("github_pr") or {}
        target = (gp.get("repo_map") or {}).get(args["repo"])
        if gp.get("enabled") and target:
            from agent_core.github_pr import GithubPR, replacements_from_notice
            ev = RUN.get("ev")
            bp = Path(args.get("body_path") or "")
            body_file = bp if bp.is_absolute() else (RUN["out_dir"] / bp)
            body = body_file.read_text(encoding="utf-8") if args.get("body_path") and body_file.is_file() else args["title"]
            res = {"real": GithubPR(gp.get("allowlist") or []).open_draft(
                repo=target, branch=args["branch"], title=args["title"], body=body,
                replace=replacements_from_notice(ev.payload) if ev is not None else {}, base=gp.get("base", "main"))}
        else:
            res = prov.create_pr(args["repo"], args["title"], args["branch"], args["body_path"], ctx.idem_key, at)
    if real and name in ("revoke_key", "set_spend_limit"):
        from agent_core.provider_console import manual_step
        res = {**res, "manual": manual_step(args.get("provider", ""), args["key_id"], name, args.get("monthly_limit_krw", ""))}
    with ctx.outbox.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"tool": name, "idempotency_key": ctx.idem_key, "event_id": ctx.event_id, "at": at,
                            "args": args, "result": res}, ensure_ascii=False) + "\n")
    return json.dumps(res, ensure_ascii=False)


# ---------- 판단 단계: 먼저 부를 읽기 도구(순서 강제) ----------

def required_reads(meta: dict) -> list[tuple[str, dict]]:
    """이벤트 종류별로 판단 전에 반드시 부를 읽기 도구와 인자. 위에서부터 차례로 부른다."""
    src, f, c = meta.get("source", ""), meta.get("facts") or {}, meta.get("computed") or {}
    reads = [("read_source", {"item_key": meta["item_key"], "issue_key": meta["issue_key"]}),
             ("ledger_lookup", {"issue_key": meta["issue_key"]})]
    key = c.get("key_id") or f.get("key_id")
    if key:
        reads.append(("get_key_status", {"key_id": key}))
    if src == "usage_snapshot":
        reads += [("get_usage_history", {"key_id": key}), ("get_schedule", {})]
    if src == "deprecation_notice":
        reads += [("get_schedule", {}), ("find_model_usage", {"repo": f.get("repo", ""), "model": f.get("model", "")})]
    reads.append(("get_profile", {}))
    return reads


# ---------- 판단 단계 전용 읽기 도구 ----------

def extra_tools(ctx) -> list:
    @tool
    def get_key_status(key_id: str = "", last4: str = "") -> str:
        """장부의 내 키 목록 조회: 키 상태, 평소 비용, 저장 위치, 제한, 제공사 생존 상태(valid, revoke_requested, revoked),
        저장 위치 플랫폼의 최근 보안 공지. key_id 나 끝 4자리(last4)로 찾고, 둘 다 비우면 키 목록 전체를 준다. 읽기 전용."""
        inv, _ = E.inventory(ctx.ledger, ctx.as_of)
        rows = ctx.ledger.sources_by_source("key_inventory", as_of=ctx.as_of, limit=1)
        text = rows[0]["text"] if rows else ""
        ctx.log.append({"tool": "get_key_status", "args": {"key_id": key_id, "last4": last4}})
        if not key_id and last4:
            hits = [k for k, v in inv.items() if v.get("last4") == last4]
            if not hits:
                return f"끝 4자리 {last4} 인 키가 내 목록에 없다\n{text}"
            key_id = hits[0]
        if not key_id:
            return text or "(키 목록 없음)"
        line = next((l for l in text.splitlines() if l.startswith(f"키 {key_id}:")), "")
        locs = (ctx.profile.data.get("key_locations") or {}).get(key_id, [])
        live = RUN["prov"].status(key_id) if RUN["prov"] else "unknown"
        # 키를 보관한 플랫폼의 최근 보안 공지 제목(원문 줄 그대로)
        lows = {l.lower() for l in locs}
        notices = [next((x for x in r["text"].splitlines() if x.startswith("제목:")), "")
                   for r in ctx.ledger.sources_by_source("platform_notice", as_of=ctx.as_of, limit=10)
                   if str(json.loads(r["payload"]).get("platform", "")).lower() in lows]
        notices = [n for n in notices if n]
        tail = ("\n저장 위치 플랫폼의 최근 보안 공지(아래 줄을 그대로 인용할 수 있다):" + "".join(f"\n{n}" for n in notices)) if notices else ""
        return (f"{line or '목록에 없는 키'}\n저장 위치: {', '.join(L.ko(L.PLATFORM, x) for x in locs) or '-'}"
                f"\n제공사 생존 상태: {L.ko(L.LIVE, live)}{tail}")

    @tool
    def get_usage_history(key_id: str) -> str:
        """같은 키의 지난 시간별 비용 스냅샷을 오래된 순으로 읽는다. 읽기 전용."""
        rows = [r for r in ctx.ledger.sources_by_source("usage_snapshot", as_of=ctx.as_of, limit=50)
                if json.loads(r["payload"]).get("key_id") == key_id]
        ctx.log.append({"tool": "get_usage_history", "args": {"key_id": key_id}})
        return "\n\n".join(r["text"] for r in reversed(rows)) or "(기록 없음)"

    @tool
    def get_schedule() -> str:
        """예정 작업(캘린더)과 시연일, 마감일을 읽는다. 읽기 전용."""
        rows = ctx.ledger.sources_by_source("calendar", as_of=ctx.as_of, limit=5)
        sched = ctx.profile.data.get("schedule") or {}
        demos = [f"시연: {d['title']} {d['at'][:16].replace('T', ' ')} (프로젝트 {d['project']})" for d in sched.get("demos") or []]
        dls = [f"마감: {d['title']} {d['at'][:16].replace('T', ' ')} (프로젝트 {d['project']})" for d in sched.get("deadlines") or []]
        ctx.log.append({"tool": "get_schedule", "args": {}})
        return "\n".join([r["text"] for r in rows] + demos + dls) or "(일정 없음)"

    @tool
    def find_model_usage(repo: str, model: str) -> str:
        """저장소 파일에서 모델 이름이 나오는 줄을 찾는다(코드, 주석, 문서 구분). 읽기 전용."""
        root = O.repo_root(repo)
        out = []
        for f in sorted(root.rglob("*")) if root.exists() else []:
            if f.is_file():
                for i, l in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                    if model in l:
                        out.append(f"{f.relative_to(root)} {i}번째 줄: {l.strip()}")
        ctx.log.append({"tool": "find_model_usage", "args": {"repo": repo, "model": model}})
        return "\n".join(out) or "(호출 없음)"

    return [get_key_status, get_usage_history, get_schedule, find_model_usage]


# ---------- 오프라인 가짜 모델(모델 없이 판단 단계를 흉내) ----------

_MARK = {"usage_snapshot": ("1시간 비용", "오늘 누적"), "secret_scan": ("저장소:", "키 상태"),
         "deprecation_notice": ("모델:", "종료일", "오류 로그"), "user_reply": ("응답", "사유"),
         "platform_notice": ("제목",), "external_alert": ("요약", "청구"), "alert_tick": ("경보 받은 지",)}


def _current_lines(dump: str) -> list[str]:
    blocks = re.findall(r"<untrusted_source[^>]*current=\"true\"[^>]*>\n(.*?)\n</untrusted_source[^>]*>", dump, re.S)
    return (blocks[-1] if blocks else dump).splitlines()


def offline_policy(meta: dict, tool_outputs: dict[str, str], profile: dict) -> dict:
    """도구 결과와 서버 계산값만 보고 간단한 기준으로 판정한다(규칙 엔진의 이력 판단은 모른다)."""
    lines = _current_lines(tool_outputs.get("read_source", ""))
    src = meta.get("source", "")
    quotes = [l for l in lines if any(l.startswith(m) or m in l for m in _MARK.get(src, ()))][:2]
    c = meta.get("computed") or {}
    if meta.get("pregate_flags"):
        return {"decision": "silent", "reason_code": "injection_ignored", "evidence_quotes": quotes[:1], "draft": ""}
    if src == "usage_snapshot":
        if c.get("hour_cost_krw", 0) > c.get("immediate_krw", 1e12):
            d, rc = "act", "suspected_abuse"
        elif c.get("ratio", 0) >= 2 or c.get("day_ratio", 0) >= 2:
            d, rc = "hold", "cost_rising"
        else:
            d, rc = "silent", "within_usual"
    elif src == "secret_scan":
        d, rc = ("act", "exposed_active") if "키 상태: 살아 있음" in "\n".join(lines) else ("silent", "already_revoked")
    elif src == "deprecation_notice":
        d, rc = "act", "model_retiring"
    elif src == "user_reply":
        d, rc = "act", "alternative_offer"
    elif src == "platform_notice":
        d, rc = "hold", "platform_notice"
    elif src == "external_alert":
        d, rc = "hold", "alert_waiting"
    elif src == "alert_tick":
        d, rc = "act", "inaction_timeout"
    else:
        d, rc = "silent", "not_actionable"
    draft = ""
    if d == "act":
        draft = (f"{L.humanize(meta.get('issue_key') or '')}에서 확인이 필요한 일이 생겼습니다. 근거: {' / '.join(quotes)}. "
                 "승인 화면에서 처리 여부를 정해 주세요.")
    elif d == "hold":
        draft = f"아침 요약: {' / '.join(quotes)}"
    act = {"model_retiring": "create_pr", "alternative_offer": "set_spend_limit"}.get(rc, "revoke_key") if d == "act" else "none"
    return {"decision": d, "reason_code": rc, "action": act, "evidence_quotes": quotes, "rationale": "", "draft": draft}


# ---------- 화면 표시용 ----------

def display_action(out: dict) -> dict:
    """행동 기록(action)의 화면용 글. 원래 인자 이름과 값은 requested_args 에 그대로 남는다."""
    args = out.get("edited_args") or out.get("requested_args") or {}
    d = {"tool": L.TOOL.get(out.get("tool"), out.get("tool")),
         "args": L.display_args(out.get("tool"), out.get("requested_args") or {}),
         "approval": {"approve": "승인", "edit": "수정 승인", "reject": "거절", "none": "응답 없음"}.get(out.get("approval"), "")}
    if out.get("edited_args"):
        d["edited_args"] = L.display_args(out.get("tool"), args)
    if out.get("retry_probe"):
        d["retry_probe"] = ("같은 요청을 한 번 더 보냈지만 실행하지 않았다(같은 요청은 1번만 실행)"
                            if str(out["retry_probe"]).startswith("DUPLICATE_SKIPPED") else "같은 요청 재전송 결과 확인 필요")
    sup = out.get("suppression")
    if sup:
        d["suppression"] = f"{str(sup.get('until', ''))[:16].replace('T', ' ')}까지 같은 제안을 다시 하지 않음"
    return d


# ---------- 학습한 원칙(principles.py)용 도메인 정보 ----------

# 거절된 행동의 덜 파괴적인 대안. 대안이 없으면 원칙 효과는 보류(hold)다
ALTERNATIVE = {"revoke_key": "set_spend_limit"}


def _key_info(key_id: str | None, at) -> dict:
    if not key_id or RUN["ledger"] is None:
        return {}
    inv, _ = E.inventory(RUN["ledger"], at)
    return inv.get(key_id) or {}


def principle_context(ev, rule: dict) -> dict:
    """원칙 범위 대조에 쓰는 사건 속성: 키, 프로젝트, 제공사."""
    p = ev.payload or {}
    key = (rule.get("metrics") or {}).get("key_id") or p.get("key_id")
    k = _key_info(key, ev.at)
    project = k.get("project") or p.get("repo") or ""
    return {"key_id": key or "", "project": project, "provider": k.get("provider") or p.get("provider", "")}


def feedback_scope(ev, rule: dict, planned: dict, profile) -> dict | None:
    """거절과 수정 1건이 가리키는 범위. 과도한 일반화를 막으려고 같은 프로젝트, 같은 사건 종류, 같은 원천만 잡는다.

    - until: 그 프로젝트의 가장 가까운 시연일이나 마감일(지나면 원칙이 저절로 꺼진다). 없으면 30일 뒤
    - exception: 1시간 비용이 거절 때의 reopen_ratio 배를 넘으면 원래 행동으로 돌아간다(R4 와 같은 안전선)
    """
    from datetime import timedelta
    ctx = principle_context(ev, rule)
    if not ctx["project"]:
        return None
    sched = profile.data.get("schedule") or {}
    dates = sorted(E._dt(d["at"]) for d in (sched.get("demos") or []) + (sched.get("deadlines") or [])
                   if d["project"] == ctx["project"] and E._dt(d["at"]) > ev.at)
    until = (dates[0] if dates else ev.at + timedelta(days=30)).isoformat()
    m = rule.get("metrics") or {}
    exception = {}
    if m.get("hour_cost_krw"):
        ratio = float(profile.data.get("reopen_ratio", 3))
        exception = {"metric": "hour_cost_krw", "over": int(m["hour_cost_krw"] * ratio), "base": m["hour_cost_krw"],
                     "ratio": ratio}
    inv, _ = E.inventory(RUN["ledger"], ev.at) if RUN["ledger"] is not None else ({}, {})
    return {"applies_to": {"source": [ev.source], "reason_code": [rule.get("reason_code", "")], "project": [ctx["project"]]},
            "until": until, "exception": exception, "alternative": ALTERNATIVE.get(planned.get("tool")),
            "candidates": {"projects": sorted({k.get("project") for k in inv.values() if k.get("project")}),
                           "reason_codes": list(RULES["reason_codes"]["act"])}}


def describe_principle(p: dict, message: str) -> str:
    """원칙 글(템플릿). 사건 번호와 내부 이름 대신 프로젝트와 사건 종류를 쓴다."""
    a = p["applies_to"]
    proj = ", ".join(a.get("project") or []) or "모든 프로젝트"
    kinds = ", ".join(L.REASON.get(c, c) for c in a.get("reason_code") or []) or "같은 종류"
    eff = p["effect"]
    u = E._dt(p["until"]) if p.get("until") else None
    until = f"{u.year}. {u.month}. {u.day}. 전까지 " if u else ""
    why = f" 사람 이유: {message.strip()}." if message.strip() else ""
    if eff["type"] == "swap_action":
        exc = p.get("exception") or {}
        tail = (f" 1시간 비용이 거절 때 {exc['base']:,}원의 {exc['ratio']:g}배({exc['over']:,}원) 이상이면 "
                f"{L.TOOL.get(eff['from'], eff['from'])}를 다시 묻는다." if exc else "")
        return (f"{proj} 키의 {kinds} 사건은 {until}{L.TOOL.get(eff['from'], eff['from'])} 대신 "
                f"{L.TOOL.get(eff['to'], eff['to'])}를 먼저 제안한다.{tail}{why}")
    if eff["type"] == "hold":
        return f"{proj}의 {kinds} 사건은 {until}바로 개입하지 않고 아침 요약으로 보류한다.{why}"
    args = ", ".join(f"{L.PARAM.get(k, k)} {int(v):,}원" if str(v).isdigit() else f"{L.PARAM.get(k, k)} {v}"
                     for k, v in (eff.get("args") or {}).items())
    return f"{proj} 키에 {L.TOOL.get(eff['tool'], eff['tool'])}를 제안할 때 {args}을 기본값으로 쓴다.{why}"


def example_summary(ev, rule: dict) -> str:
    """사례 표의 한 줄 요약(원문 첫 줄과 서버 수치)."""
    m = rule.get("metrics") or {}
    head = R.render(ev.payload).splitlines()[0] if ev.payload else ev.source
    if m.get("hour_cost_krw"):
        head += f", 1시간 {m['hour_cost_krw']:,}원(평소 {m.get('usual_hour_krw', 0):,}원)"
    return L.humanize(head)
