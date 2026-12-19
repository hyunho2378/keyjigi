"""사전 차단: LLM 없이 침묵을 거른다(원문 변조, 재수집, 같은 내용, 음소거, 억제, 이미 알린 사실, 해결 건)."""
from __future__ import annotations

from .ledger import Ledger, fact_key


def changed_fields(facts: dict[str, str], known: dict[str, str], watch: list[str]) -> list[str]:
    return [f for f, v in facts.items() if f in watch and f in known and known[f] != v]


def pregate(ev, *, ledger: Ledger, profile, rules: dict, adapter, issue_key: str, sender: str,
            facts: dict[str, str], text: str) -> dict:
    now = ev.at
    checks: list[dict] = []
    out = {"result": "pass", "reason_code": "", "checks": checks, "rule_ids": [], "reopen": [], "flags": []}

    def stop(result: str, code: str, **extra):
        out.update(result=result, reason_code=code, **extra)
        return out

    # 0. 원본이 그대로인가(이벤트에 적힌 해시와 지금 내용의 해시)
    raw_ok = ev.payload_raw_ok if ev.payload_raw_ok is not None else ev.hash_ok  # 가리기(redact) 전에 잰 값
    checks.append({"check": "hash_integrity", "ok": raw_ok})
    if not raw_ok:
        return stop("hold", "source_changed")

    # 1. 재수집(같은 항목, 같은 리비전)
    seen_rev = ledger.has_revision(ev.item_key, ev.revision)
    checks.append({"check": "same_item_revision", "hit": seen_rev})
    if seen_rev:
        return stop("silent", "duplicate_content")

    # 2. 같은 내용 해시(다른 채널에 같은 글을 붙여 넣은 경우 포함)
    dup = ledger.has_hash(ev.content_sha256)
    checks.append({"check": "content_hash", "hit": bool(dup), "match": dup})
    if dup:
        return stop("silent", "duplicate_content")

    # 2-1. 맥락 전용 원문(예: 내 작업 일정). 장부에만 넣고 말하지 않는다. 판단 때 읽기 도구로 본다
    ctx_only = ev.source in rules.get("context_sources", [])
    checks.append({"check": "context_source", "hit": ctx_only})
    if ctx_only:
        return stop("silent", "context_only")

    # 2-2. 도메인 전용 LLM 없는 차단(예: 평소 범위 안 비용 스냅샷)
    hook = adapter.pregate_hook(ev, {"ledger": ledger, "profile": profile, "issue_key": issue_key, "facts": facts})
    checks.append({"check": "domain_hook", "hit": bool(hook) and hook.get("result") != "pass",
                   "result": {k: v for k, v in (hook or {}).items() if k != "rule"} or None})
    if hook and hook.get("rule"):
        out["domain_rule"] = hook["rule"]
    if hook and hook.get("result") != "pass":
        return stop(hook["result"], hook["reason_code"], rule_ids=hook.get("rule_ids", []))
    if hook:
        # 도메인 규칙 엔진이 판정을 맡는다: 음소거, 억제, 사실 지문, 해결 건 확인은 도메인 규칙이 대신한다
        out["reopen"] = list(hook.get("reopen") or [])
        hits = [p for p in rules.get("injection_patterns", []) if p.lower() in text.lower()]
        checks.append({"check": "injection_patterns", "hits": hits})
        if hits:
            out["flags"].append("suspicious_instructions")
        return out

    # 3. 명시 규칙: 음소거한 보낸 사람
    muted = profile.muted_by(sender)
    checks.append({"check": "mute_sender", "hit": bool(muted)})
    if muted:
        return stop("silent", "muted_sender", rule_ids=[muted])

    known = ledger.known_values(issue_key)

    # 4. 억제 레코드(거절 뒤 같은 제안). 다시 여는 조건이 생기면 통과
    sups = ledger.active_suppressions(issue_key, now)
    if sups:
        reopen = sorted({f for s in sups for f in changed_fields(facts, known, s["reopen_if"])})
        checks.append({"check": "suppression", "hit": True, "reopen": reopen,
                       "until": [s["until"] for s in sups]})
        if not reopen:
            return stop("silent", "suppressed")
        out["reopen"] = reopen
    else:
        checks.append({"check": "suppression", "hit": False})

    # 5. 사실 지문: 이 원문의 사실이 모두 이미 알린 사실인가
    keys = [fact_key(issue_key, f, v) for f, v in facts.items()]
    already = ledger.notified(keys)
    all_known = bool(keys) and len(already) == len(keys)
    checks.append({"check": "fact_fingerprint", "facts": keys, "already_notified": already})
    if all_known:
        return stop("silent", "duplicate_fact")

    # 6. 이미 해결된 사안. 다시 여는 조건이 생기면 통과
    iss = ledger.issue(issue_key)
    if iss and iss["status"] == "resolved":
        reopen = changed_fields(facts, known, rules["reopen_if"])
        checks.append({"check": "resolved", "hit": True, "reopen": reopen})
        if not reopen:
            return stop("silent", "already_resolved")
        out["reopen"] = sorted(set(out["reopen"]) | set(reopen))
    else:
        checks.append({"check": "resolved", "hit": False})

    # 7. 원문 속 지시 패턴 표시(차단하지 않고 판단 단계에 알린다)
    hits = [p for p in rules.get("injection_patterns", []) if p.lower() in text.lower()]
    checks.append({"check": "injection_patterns", "hits": hits})
    if hits:
        out["flags"].append("suspicious_instructions")
    return out
