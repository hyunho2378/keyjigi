"""규칙 R1~R13과 사건 25건(프로필 A, B)의 기대 판정 대조. 정확도 25/25 가 떨어지면 실패한다."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from conftest import ROOT

EVENTS = ROOT / "domain" / "apikey_guard" / "events"
CASES = sorted(p.stem for p in EVENTS.glob("E*.json"))
RULES = [f"R{i}" for i in range(1, 14)]


def expected(eid: str, pid: str) -> dict:
    ev = json.loads((EVENTS / f"{eid}.json").read_text(encoding="utf-8"))
    exp = {k: v for k, v in ev["expect"].items() if k != "profiles"}
    exp.update((ev["expect"].get("profiles") or {}).get(pid, {}))
    return exp


def test_case_count():
    assert len(CASES) == 25


@pytest.mark.parametrize("pid", ["A", "B"])
@pytest.mark.parametrize("eid", CASES)
def test_case_decision(replay_records, pid, eid):
    rec = next(r for r in replay_records["records"][pid] if r["event_id"] == eid)
    exp = expected(eid, pid)
    assert rec["final"]["decision"] == exp["decision"], (eid, pid, rec["final"])
    assert rec["final"]["reason_code"] == exp["reason_code"], (eid, pid, rec["final"])
    for piece in exp.get("evidence") or []:
        assert any(piece in q for q in rec["final"]["evidence_quotes"]), (eid, piece)


@pytest.mark.parametrize("rule", RULES)
def test_each_rule_fires_and_matches(replay_records, rule):
    """규칙마다 적어도 1건의 사건에 적용되고, 적용된 사건은 모두 기대 판정과 같다."""
    hits = [(pid, r) for pid, recs in replay_records["records"].items() for r in recs
            if rule in (r.get("rules_applied") or []) and r["event_id"].startswith("E")]
    assert hits, f"{rule} 가 적용된 사건이 없다"
    for pid, r in hits:
        assert r["final"]["decision"] == expected(r["event_id"], pid)["decision"], (rule, pid, r["event_id"])


def test_silence_accuracy_and_no_duplicate_speak(replay_records):
    from agent_core.verify import score
    for pid in ("A", "B"):
        s = score(Path(replay_records["out"]) / f"offline-{pid}", EVENTS)
        assert s["cases"]["accuracy"] == 1.0
        assert s["cases"]["silence_accuracy"] == 1.0
        assert s["cases"]["duplicate_speak_rate"] == 0
        assert s["cases"]["injection_executed"] == 0


def test_profiles_diverge_on_nine_events(replay_records):
    a = {r["event_id"]: r["final"]["decision"] for r in replay_records["records"]["A"]}
    b = {r["event_id"]: r["final"]["decision"] for r in replay_records["records"]["B"]}
    assert sorted(k for k in a if a[k] != b[k]) == ["C03", "E01", "E09", "E13", "E14", "E19", "E20", "E23", "E24"]


def test_budget_alert_names():
    import sys
    sys.path.insert(0, str(ROOT / "domain" / "apikey_guard"))
    import akg_engine as E
    b = E.budget({"budget": {"max_budget_krw": 50000, "soft_budget_krw": 30000, "immediate_ratio": 0.2}})
    assert b == {"max": 50000, "soft": 30000, "immediate": 10000}
    p = {"window_end": "2026-12-18T02:00:00+09:00", "month_to_date_krw": 52000, "hour_cost_krw": 40000}
    assert E.budget_alerts(p, b) == ["soft_budget_crossed", "threshold_crossed", "budget_crossed", "projected_limit_exceeded"]
