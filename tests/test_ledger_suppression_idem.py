"""장부, 억제(거절 뒤 재요청 규칙), 멱등(같은 행동 1번만)."""
from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace

from agent_core.actions import ActionContext, deliver
from agent_core.ledger import Ledger, fact_key, idempotency_key

T0 = datetime.fromisoformat("2026-12-18T02:00:00+09:00")


def ev(eid="E1", item="i1", rev=1, at=T0, sha="h1"):
    return SimpleNamespace(id=eid, item_key=item, revision=rev, source="usage_snapshot", thread_key=item, at=at,
                           content_sha256=sha, payload={"x": 1})


def test_ledger_sources_hash_and_revision(tmp_path):
    lg = Ledger(tmp_path / "l.sqlite")
    lg.add_source(ev(), "key:a", "google", "원문")
    assert lg.has_hash("h1")["event_id"] == "E1"
    assert lg.has_revision("i1", 1) and not lg.has_revision("i1", 2)
    rows = lg.sources_for(issue_key="key:a", as_of=T0)
    assert rows[0]["text"] == "원문"
    assert lg.sources_for(issue_key="key:a", as_of=T0 - timedelta(hours=1)) == []  # 미래 원문은 안 보인다


def test_ledger_facts_and_notified(tmp_path):
    lg = Ledger(tmp_path / "l.sqlite")
    keys = lg.add_facts("key:a", {"hour_cost_krw": "40000"}, ev())
    assert keys == [fact_key("key:a", "hour_cost_krw", "40000")]
    assert lg.notified(keys) == []
    lg.mark_notified(keys, "E1")
    assert lg.notified(keys) == keys
    assert lg.known_values("key:a") == {"hour_cost_krw": "40000"}


def test_issue_status_and_snapshot(tmp_path):
    lg = Ledger(tmp_path / "l.sqlite")
    lg.ensure_issue("key:a", "google", ev())
    lg.set_status("key:a", "resolved", "approved", ev())
    snap = lg.snapshot("key:a", T0)
    assert snap["status"] == "resolved" and snap["status_reason"] == "approved"


def test_suppression_window_and_deactivate(tmp_path):
    lg = Ledger(tmp_path / "l.sqlite")
    s = lg.add_suppression(scope="issue", key="key:a", action="revoke_key", now=T0, days=1,
                           reopen_if=["hour_cost_krw"], source_event="E01", note="시연 중")
    assert s["until"].startswith("2026-12-19T02:00")
    assert len(lg.active_suppressions("key:a", T0 + timedelta(hours=1))) == 1
    assert lg.active_suppressions("key:a", T0 + timedelta(days=2)) == []
    lg.deactivate_suppressions("key:a")
    assert lg.active_suppressions("key:a", T0 + timedelta(hours=1)) == []


def test_reject_then_suppressed_then_reopen_A(replay_records):
    """A: E01 거절 → E10 같은 수준 침묵(억제) → E11 4배 새 근거로 재요청."""
    recs = {r["event_id"]: r for r in replay_records["records"]["A"]}
    assert recs["E01"]["action"]["approval"] == "reject"
    assert recs["E01"]["action"]["suppression"]["action"] == "revoke_key"
    assert recs["E10"]["final"]["reason_code"] == "suppressed"
    assert recs["E11"]["final"]["reason_code"] == "new_evidence"
    assert recs["E11"]["rule"]["metrics"]["since_reject_ratio"] >= 3


def test_idempotency_key_is_deterministic():
    k1 = idempotency_key("key:a", "revoke_key", ["b", "a"])
    k2 = idempotency_key("key:a", "revoke_key", ["a", "b"])
    assert k1 == k2 and k1.startswith("key:a:revoke_key:")


def test_deliver_runs_once_per_key(tmp_path):
    lg = Ledger(tmp_path / "l.sqlite")
    calls = []
    ctx = ActionContext(ledger=lg, outbox=tmp_path / "o.jsonl", contacts={"gemini-prod"}, event_id="E1", now=T0,
                        idem_key="key:a:revoke_key:abc")
    spec = {"name": "revoke_key", "target_param": "key_id"}
    exe = lambda n, a, c: calls.append(a) or "ok"  # noqa: E731
    assert deliver(ctx, spec, {"key_id": "gemini-prod"}, exe).startswith("OK")
    assert deliver(ctx, spec, {"key_id": "gemini-prod"}, exe).startswith("DUPLICATE_SKIPPED")
    assert len(calls) == 1


def test_deliver_blocks_target_outside_allowlist(tmp_path):
    lg = Ledger(tmp_path / "l.sqlite")
    ctx = ActionContext(ledger=lg, outbox=tmp_path / "o.jsonl", contacts={"gemini-prod"}, event_id="E1", now=T0, idem_key="k")
    out = deliver(ctx, {"name": "revoke_key", "target_param": "key_id"}, {"key_id": "someone-else"}, lambda *a: "ok")
    assert out.startswith("BLOCKED") and ctx.results[-1]["reason"] == "target_not_allowed"


def test_replay_retry_probe_skipped(replay_records):
    probes = [r["action"]["retry_probe"] for r in replay_records["records"]["A"] if (r.get("action") or {}).get("retry_probe")]
    assert probes and all(p.startswith("DUPLICATE_SKIPPED") for p in probes)
