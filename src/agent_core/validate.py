"""서버 검증과 명시 규칙 적용. LLM 판정은 여기를 통과해야 최종이 된다."""
from __future__ import annotations

import re
from datetime import datetime

_WS = re.compile(r"\s+")
_ADDR = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def _norm(s: str) -> str:
    return _WS.sub(" ", s).strip()


def validate(verdict: dict, *, rules: dict, visible_text: str, contacts: set[str]) -> tuple[dict, dict]:
    """근거 인용이 원문에 없으면 지우고, 이유 코드가 닫힌 목록 밖이면 침묵으로 바꾼다."""
    v = dict(verdict)
    report = {"stripped_quotes": [], "changes": []}
    allowed = rules["reason_codes"].get(v["decision"], [])
    if v["reason_code"] not in allowed:
        report["changes"].append(f"reason_code '{v['reason_code']}' 는 {v['decision']} 목록 밖이라 침묵으로 바꿈")
        return {**v, "decision": "silent", "reason_code": "invalid_reason", "draft": ""}, report

    text = _norm(visible_text)
    kept = []
    for q in v.get("evidence_quotes") or []:
        (kept if _norm(q) and _norm(q) in text else report["stripped_quotes"]).append(q)
    v["evidence_quotes"] = kept

    if v["decision"] in ("act", "ask") and not kept:
        report["changes"].append("남은 근거가 없어 침묵으로 바꿈")
        return {**v, "decision": "silent", "reason_code": "no_evidence", "draft": ""}, report

    # 초안에 허용 목록 밖 주소가 있으면 보류(원문에서 온 주소가 행동으로 새는 것을 막는다)
    bad = [a for a in _ADDR.findall(v.get("draft") or "") if a not in contacts]
    if v["decision"] == "act" and bad:
        report["changes"].append(f"초안에 허용 목록 밖 주소 {bad} 가 있어 보류")
        return {**v, "decision": "hold", "reason_code": "untrusted_recipient"}, report
    if v["decision"] not in ("act", "ask"):
        v["draft"] = ""
    return v, report


def apply_rules(v: dict, *, profile, now: datetime, facts: dict[str, str], deadline: str | None) -> tuple[dict, list[str]]:
    """명시 규칙을 결정론으로 적용한다(조용한 시간이면 3일 밖 마감은 보류). 마감 필드는 도메인 deadline() 이 고른다."""
    if v["decision"] not in ("act", "ask"):
        return v, []
    due = None
    if deadline:
        due = datetime.fromisoformat(deadline)
        due = due if due.tzinfo else due.replace(tzinfo=now.tzinfo)
    rid = profile.quiet_rule(now, due)
    if rid:
        return {**v, "decision": "hold", "reason_code": "quiet_hours", "held_draft": v.get("draft", ""), "draft": ""}, [rid]
    return v, []
