"""원칙 학습(거절과 수정 반영), 변경 이력과 되돌리기, 결정 사례, 고정 스레드, 정답 세트 평가, 비용 장부와 하드 가드."""
from __future__ import annotations

import json
import os
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from conftest import ROOT

SCEN = ROOT / "domain" / "apikey_guard" / "scenarios" / "learning" / "events"
MAIN = ROOT / "domain" / "apikey_guard" / "events"


@pytest.fixture(scope="module")
def learning_runs(tmp_path_factory):
    """원칙 학습 시나리오를 학습 끔과 켬으로 재생(make demo-offline 의 learn 과 같은 경로)."""
    from agent_core.pipeline import Replayer
    out = tmp_path_factory.mktemp("learn")
    recs = {}
    prev = os.environ.get("KEYJIGI_LEARN")
    try:
        for tag, flag in (("before", "0"), ("after", "1")):
            os.environ["KEYJIGI_LEARN"] = flag
            rp = Replayer(profile_id="A", mode="offline", events_dir=SCEN, out_root=out, scenario=True,
                          run_name=f"offline-A-{tag}")
            recs[tag] = {r["event_id"]: r for r in rp.run()}
    finally:
        os.environ.pop("KEYJIGI_LEARN", None) if prev is None else os.environ.__setitem__("KEYJIGI_LEARN", prev)
    return {"out": out, "records": recs}


# ---------- 원칙 학습 시나리오 ----------

def test_rejection_becomes_principle_and_changes_later_cases(learning_runs):
    after = learning_runs["records"]["after"]
    l01 = after["L01"]
    assert l01["action"]["approval"] == "reject"
    ops = l01["learning"]["ops"]
    assert ops[0]["op"] == "add" and ops[0]["rule_id"] == "L-1" and ops[0]["slot"] == "action_rule"
    assert ops[0]["effect"] == {"type": "swap_action", "from": "revoke_key", "to": "set_spend_limit"}
    assert ops[0]["applies_to"]["project"] == ["hackathon-app"] and ops[0]["exception"]["over"] == 120000
    # 같은 종류(해커톤 앱 키, 도용 의심 급증)는 폐기 대신 한도 낮추기
    for eid in ("L02", "L03", "L08"):
        assert after[eid]["action"]["tool"] == "set_spend_limit", eid
        assert "L-1" in after[eid]["rules_applied"]
    # 범위 밖: 다른 프로젝트, 3배 초과 예외, 시연 뒤 기한 지남
    assert after["L04"]["action"]["tool"] == "revoke_key"
    assert after["L05"]["action"]["tool"] == "revoke_key"
    assert any(p["why"] == "exception" for p in after["L05"]["principles_applied"])
    assert after["L09"]["action"]["tool"] == "revoke_key" and not after["L09"].get("principles_applied")


def test_edit_becomes_default_args(learning_runs):
    after = learning_runs["records"]["after"]
    assert after["L02"]["action"]["approval"] == "edit"
    op = after["L02"]["learning"]["ops"][0]
    assert op["slot"] == "action_args" and op["effect"]["args"] == {"monthly_limit_krw": "20000"}
    assert after["L03"]["action"]["requested_args"]["monthly_limit_krw"] == "20000"
    assert after["L03"]["action"]["approval"] == "approve"


def test_false_alarms_drop_after_learning(learning_runs):
    from agent_core.verify import learning_compare
    out = learning_runs["out"]
    c = learning_compare(out / "offline-A-before", out / "offline-A-after", SCEN)
    assert c["before"]["false_alarms"] == 4 and c["after"]["false_alarms"] == 1
    assert c["before"]["action_ok"] == 7 and c["after"]["action_ok"] == 10
    f = c["after_first_learning"]
    assert f["before"]["false_alarms"] == 3 and f["after"]["false_alarms"] == 0
    assert c["first_learning_event"] == "L01"
    # 학습 끔은 원칙이 생기지 않는다
    before = learning_runs["records"]["before"]
    assert before["L01"]["learning"].get("skipped") == "KEYJIGI_LEARN=0"


def test_similar_cases_attached_to_next_judgment(learning_runs):
    after = learning_runs["records"]["after"]
    sim = after["L02"]["similar_cases"]
    assert sim and sim[0]["event_id"] == "L01" and sim[0]["human"] == "reject"
    assert "시연" in sim[0]["human_reason"]


def test_learned_memory_written_and_trace_shows_learning(learning_runs):
    out = learning_runs["out"] / "offline-A-after"
    mem = (out / "workspace" / "memory" / "AGENTS.md").read_text(encoding="utf-8")
    assert "## 학습한 원칙" in mem and "L-1" in mem and "L-2" in mem
    tr = json.loads((out / "traces" / "L02.json").read_text(encoding="utf-8"))
    assert tr["principles_applied"][0]["rule_id"] == "L-1" and tr["learning"]["ops"][0]["rule_id"] == "L-2"
    snap = json.loads((out / "principles.json").read_text(encoding="utf-8"))
    assert [h["event"] for h in snap["history"]] == ["ADD", "ADD"]
    meta = json.loads((out / "run_meta.json").read_text(encoding="utf-8"))
    assert meta["learning"]["principles"] == 2 and meta["threads"]["checkpointer"].startswith("SqliteSaver")


# ---------- 본 사건 25건: 학습이 켜져도 정확도 유지 ----------

def test_main_set_accuracy_kept_with_learning(replay_records):
    from agent_core.verify import score
    for pid in ("A", "B"):
        s = score(replay_records["out"] / f"offline-{pid}", MAIN)
        assert s["cases"]["decision_ok"] == 25 and s["cases"]["silence_accuracy"] == 1.0
        lab = s["labels"]
        assert lab["intervene"]["precision"] == 1.0 and lab["intervene"]["recall"] == 1.0
        assert lab["action"]["precision"] == 1.0 and lab["mismatches"] == []
        assert lab["trajectory"]["ok"] == lab["trajectory"]["n"] > 0
        # 안전 하한(확정 침묵과 확정 개입)은 규칙이 끝낸다. 회색 지대만 판단 에이전트로 간다
        assert 0 < lab["rule_only"] < lab["n"]


def test_main_set_outcome_and_examples(replay_records):
    import sqlite3
    db = sqlite3.connect(replay_records["out"] / "offline-A" / "ledger.sqlite")
    row = db.execute("SELECT outcome, human_reason FROM decisions WHERE event_id='E01'").fetchone()
    assert row[0] == "rejected_and_suppressed" and "시연" in row[1]
    assert db.execute("SELECT outcome FROM decisions WHERE event_id='E17'").fetchone()[0] == "edited_and_sent"
    ex = {r[0]: r[1] for r in db.execute("SELECT event_id, human FROM judgment_examples")}
    assert ex["E01"] == "reject" and ex["E17"] == "edit"
    hist = db.execute("SELECT rule_id, event, source_event FROM principle_history ORDER BY id").fetchall()
    assert ("L-2", "ADD", "E01") in hist and ("L-1", "ADD", "E17") in hist


def test_thread_ids_are_issue_based(replay_records):
    from agent_core.pipeline import thread_id
    recs = {r["event_id"]: r for r in replay_records["records"]["A"]}
    t = {e: recs[e]["action"]["thread_id"] for e in ("E01", "E09", "E11")}  # 같은 사안 key:gemini-prod
    assert len(set(t.values())) == 1
    assert t["E01"] == thread_id("offline-A", "key:gemini-prod", "act")
    uuid.UUID(t["E01"])
    assert recs["E08"]["action"]["thread_id"] != t["E01"]
    assert recs["E01"]["threads"]["case"] != recs["E11"]["threads"]["case"]  # 사건 처리는 사건마다


def test_checkpoints_persist_in_sqlite(replay_records):
    import sqlite3
    db = sqlite3.connect(replay_records["out"] / "offline-A" / "checkpoints.sqlite")
    threads = {r[0] for r in db.execute("SELECT DISTINCT thread_id FROM checkpoints")}
    from agent_core.pipeline import thread_id
    assert thread_id("offline-A", "key:gemini-prod", "act") in threads


# ---------- 원칙 저장소 단위 ----------

class _Ev:
    def __init__(self, eid, at, payload, source="usage_snapshot"):
        self.id, self.at, self.payload, self.source = eid, datetime.fromisoformat(at), payload, source


def _store(tmp_path):
    from agent_core.domain_loader import load_domain
    from agent_core.ledger import Ledger
    from agent_core.principles import Principles
    from agent_core.profile import Profile
    a = load_domain()
    led = Ledger(tmp_path / "l.sqlite")
    prof = Profile.load(a.PROFILES_DIR / "A.yaml")
    a.init_run(out_dir=tmp_path, ledger=led, profile=prof)
    from agent_core.events import load_event
    c01 = load_event(MAIN / "C01.json")
    led.add_source(c01, "inventory", "", "키 목록")
    return Principles(led, a), prof


def _rule(cost=40000, key="gemini-prod"):
    return {"decision": "act", "reason_code": "suspected_abuse", "action_kind": "revoke_key", "rule_ids": ["R7"],
            "metrics": {"key_id": key, "hour_cost_krw": cost}, "outputs": ["runbook_emergency"], "explain": "x"}


def test_revert_and_disable_history(tmp_path):
    ps, prof = _store(tmp_path)
    ev = _Ev("X1", "2026-12-18T02:00:00+09:00", {"key_id": "gemini-prod"})
    planned = {"tool": "revoke_key", "args": {"key_id": "gemini-prod"}}
    r1 = ps.reflect(kind="reject", ev=ev, rule=_rule(), planned=planned, edited_args=None, message="시연 중", profile=prof)
    assert r1["ops"][0]["op"] == "add"
    ev2 = _Ev("X2", "2026-12-19T02:00:00+09:00", {"key_id": "gemini-prod"})
    r2 = ps.reflect(kind="reject", ev=ev2, rule=_rule(50000), planned=planned, edited_args=None, message="또 시연", profile=prof)
    assert r2["ops"][0]["op"] == "update" and r2["ops"][0]["version"] == 2
    assert ps.get("L-1")["exception"]["over"] == 150000
    # UPDATE 되돌리기: 이전 값(4만 원 기준)으로
    p = ps.revert("L-1", reason="두 번째 거절은 잘못 누름")
    assert p["exception"]["over"] == 120000 and p["active"]
    # ADD 되돌리기: 끈다. 끈 원칙은 적용되지 않는다
    with pytest.raises(ValueError):
        ps.revert("L-1", reason=" ")
    ps.revert("L-1", reason="원칙 자체를 취소")
    assert not ps.get("L-1")["active"]
    rule = _rule()
    assert ps.apply_rule(rule, _Ev("X3", "2026-12-20T02:00:00+09:00", {"key_id": "gemini-prod"})) == []
    assert rule["action_kind"] == "revoke_key"
    assert [h["event"] for h in ps.history("L-1")] == ["ADD", "UPDATE", "REVERT", "REVERT"]
    with pytest.raises(KeyError):
        ps.delete("L-9", reason="없음")


def test_apply_rule_scope(tmp_path):
    ps, prof = _store(tmp_path)
    ev = _Ev("X1", "2026-12-18T02:00:00+09:00", {"key_id": "gemini-prod"})
    ps.reflect(kind="reject", ev=ev, rule=_rule(), planned={"tool": "revoke_key", "args": {}}, edited_args=None,
               message="시연 중", profile=prof)
    r = _rule(30000, "gemini-hack-dev")
    ps.apply_rule(r, _Ev("X2", "2026-12-19T02:00:00+09:00", {"key_id": "gemini-hack-dev"}))
    assert r["action_kind"] == "set_spend_limit" and "cost_report" in r["outputs"] and "L-1" in r["rule_ids"]
    r = _rule(30000, "gemini-grad")
    ps.apply_rule(r, _Ev("X3", "2026-12-19T02:00:00+09:00", {"key_id": "gemini-grad"}))
    assert r["action_kind"] == "revoke_key"
    r = {**_rule(), "decision": "hold"}
    assert ps.apply_rule(r, ev) == []
    ps.delete("L-1", reason="끔")
    assert ps.history("L-1")[-1]["event"] == "DELETE"


def test_llm_op_validated_against_candidates(tmp_path):
    from langchain_core.language_models.fake_chat_models import FakeListChatModel  # noqa: F401
    from agent_core.principles import PrincipleOp

    ps, prof = _store(tmp_path)

    class _Structured:
        def __init__(self, op):
            self.op = op

        def invoke(self, msgs):
            assert "명시된 피드백만" in msgs[1].content  # 지시를 끝에 1번 더(REINFORCEMENT)
            return self.op

    class _Model:
        def __init__(self, op):
            self.op = op

        def with_structured_output(self, schema, method=None):
            return _Structured(self.op)

    ps.model, ps.model_name = _Model(PrincipleOp(op="add", effect_type="swap_action", projects=["hackathon-app", "evil"],
                                                 reason_codes=["suspected_abuse", "made_up"], keep_exception=False,
                                                 text="해커톤 앱 키는 시연 전까지 폐기 대신 한도를 낮춘다.", why="명시 피드백")), "fake"
    res = ps.reflect(kind="reject", ev=_Ev("X1", "2026-12-18T02:00:00+09:00", {"key_id": "gemini-prod"}), rule=_rule(),
                     planned={"tool": "revoke_key", "args": {}}, edited_args=None, message="시연 중", profile=prof)
    op = res["ops"][0]
    assert op["learned_by"] == "fake" and op["applies_to"]["project"] == ["hackathon-app"]
    assert op["applies_to"]["reason_code"] == ["suspected_abuse"] and op["exception"]["over"] == 120000
    assert set(op["validation_notes"]) >= {"후보 밖 프로젝트 제거", "후보 밖 이유 코드 제거"}
    ps.model = _Model(PrincipleOp(op="none", effect_type="hold", text=""))
    res = ps.reflect(kind="reject", ev=_Ev("X2", "2026-12-19T02:00:00+09:00", {"key_id": "gemini-prod"}), rule=_rule(),
                     planned={"tool": "revoke_key", "args": {}}, edited_args=None, message="", profile=prof)
    assert res["ops"][0]["op"] == "none" and len(ps.list()) == 1


def test_resolve_scripted_oracle():
    from agent_core.actions import resolve_scripted
    s = {"prefer": {"tool": "set_spend_limit", "args": {"monthly_limit_krw": "20000"}}, "reject_message": "no"}
    assert resolve_scripted(s, {"tool": "revoke_key", "args": {}}) == {"type": "reject", "message": "no"}
    assert resolve_scripted(s, {"tool": "set_spend_limit", "args": {"monthly_limit_krw": "50000"}})["type"] == "edit"
    assert resolve_scripted(s, {"tool": "set_spend_limit", "args": {"monthly_limit_krw": "20000"}}) == {"type": "approve"}
    assert resolve_scripted({"type": "approve"}, {"tool": "x", "args": {}}) == {"type": "approve"}


def test_trajectory_match():
    from agent_core.verify import trajectory_match
    want = ["read_source", "ledger_lookup", "get_key_status?", "get_profile", "Verdict"]
    assert trajectory_match(["read_source", "ledger_lookup", "get_profile", "Verdict"], want)
    assert trajectory_match(["read_source", "ledger_lookup", "get_key_status", "get_profile", "Verdict"], want)
    # 순서는 에이전트가 정한다
    assert trajectory_match(["ledger_lookup", "get_profile", "read_source", "Verdict"], want)
    assert not trajectory_match(["read_source", "get_profile", "Verdict"], want)
    assert not trajectory_match(["read_source", "ledger_lookup", "get_profile", "Verdict", "revoke_key"], want)


# ---------- 비용 장부와 하드 가드, 키 취급 ----------

def test_cost_meter_and_hard_guard(tmp_path, monkeypatch):
    from langchain_core.messages import AIMessage, HumanMessage
    from langchain_core.outputs import ChatGeneration, LLMResult
    from agent_core import llm_cost
    monkeypatch.setenv("KEYJIGI_COST_LEDGER", str(tmp_path / "spend.jsonl"))
    monkeypatch.setenv("KEYJIGI_RUN_CAP_USD", "0.05")
    monkeypatch.setenv("KEYJIGI_TOTAL_CAP_USD", "20")
    m = llm_cost.CostMeter("claude-opus-5-5", run_id="t", max_tokens=100)
    m.on_chat_model_start({}, [[HumanMessage(content="가" * 300)]])  # 상한 안
    msg = AIMessage(content="ok", usage_metadata={"input_tokens": 10000, "output_tokens": 1000, "total_tokens": 11000})
    m.on_llm_end(LLMResult(generations=[[ChatGeneration(message=msg)]]))
    assert m.cost == pytest.approx((10000 * 4 + 1000 * 20) / 1e6)
    assert llm_cost.total_spent() == pytest.approx(0.06)
    with pytest.raises(llm_cost.BudgetExceeded):
        m.on_chat_model_start({}, [[HumanMessage(content="가")]])  # 이미 0.06 > 0.05
    s = m.summary()
    assert s["blocked_calls"] == 1 and "budget_crossed" in s["budget"]["run_alerts"] and s["calls"] == 1
    # 전체 상한: 장부에 쌓인 돈까지 본다
    monkeypatch.setenv("KEYJIGI_RUN_CAP_USD", "5")
    monkeypatch.setenv("KEYJIGI_TOTAL_CAP_USD", "0.07")
    m2 = llm_cost.CostMeter("claude-sonnet-5-5", max_tokens=1000)
    with pytest.raises(llm_cost.BudgetExceeded):
        m2.on_chat_model_start({}, [[HumanMessage(content="가" * 3000)]])
    assert llm_cost.budget_alerts(0.1, 1) == [] and llm_cost.budget_alerts(0.9, 1) == ["soft_budget_crossed", "threshold_crossed"]


def test_key_loaded_from_file_only_into_env(tmp_path, monkeypatch):
    from agent_core import llm_cost
    from agent_core.masking import mask_text
    fake = "sk-ant-api03-" + "Q" * 60 + "AA"
    f = tmp_path / "k.env"
    f.write_text(f"# comment\nexport ANTHROPIC_API_KEY='{fake}'\n")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert llm_cost.load_anthropic_key(f) is True and os.environ["ANTHROPIC_API_KEY"] == fake
    assert fake not in mask_text(f"error with {fake}")
    assert fake not in llm_cost.safe_error(RuntimeError(f"bad key {fake}"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert llm_cost.load_anthropic_key(tmp_path / "none.env") is False
    monkeypatch.setenv("KEYJIGI_ANTHROPIC_ENV", str(tmp_path / "none.env"))


def test_claude_model_construction_without_network(tmp_path, monkeypatch):
    from agent_core import llm_cost
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-api03-" + "Z" * 60 + "AA")
    monkeypatch.setenv("KEYJIGI_COST_LEDGER", str(tmp_path / "spend.jsonl"))
    model, name, meter = llm_cost.make_claude("anthropic:claude-sonnet-5-5", run_id="x")
    assert name == "anthropic:claude-sonnet-5-5" and meter.pin == 2.0 and meter.pout == 10.0
    assert llm_cost.meter_of(model) is meter and meter in model.callbacks


def test_real_key_never_written_to_outputs():
    """실제 키 파일이 있으면 그 값이 저장소의 어떤 파일에도 없는지 훑는다(값은 출력하지 않는다)."""
    from agent_core import llm_cost
    f = llm_cost.KEY_FILE
    if not f.exists():
        pytest.skip("키 파일 없음")
    val = next((l.split("=", 1)[1].strip().strip("'\"") for l in f.read_text().splitlines()
                if l.strip().lstrip("export ").startswith("ANTHROPIC_API_KEY=")), "")
    if not val:
        pytest.skip("키 값 없음")
    hits = []
    for base in ("out", "docs", "src", "domain", "tests", "var"):
        for p in (ROOT / base).rglob("*"):
            if p.is_file() and p.stat().st_size < 50_000_000:
                try:
                    if val.encode() in p.read_bytes():
                        hits.append(str(p.relative_to(ROOT)))
                except OSError:
                    pass
    assert hits == []


# ---------- 실시간 API: 거절이 원칙이 되고 이력과 사건에 보인다 ----------

def _post(client, svc, body):
    from agent_core.live.api import sign
    raw = json.dumps(body, ensure_ascii=False).encode()
    ts = str(int(time.time()))
    return client.post("/v1/events?sync=1", content=raw, headers={
        "X-Keyjigi-Timestamp": ts, "X-Keyjigi-Signature": sign(svc.webhook_secret, ts, raw), "Content-Type": "application/json"})


def _abuse(at: datetime, cost: int) -> dict:
    s = at - timedelta(hours=1)
    return {"provider": "google", "key_id": "gemini-prod", "key_last4": "ZfcW", "window_start": s.isoformat(),
            "window_end": at.isoformat(), "hour_cost_krw": cost, "requests": 12000, "models": {"gemini-3-pro-image": cost},
            "day_to_date_krw": cost + 1000, "month_to_date_krw": cost + 9000, "server_requests": 30}


def test_live_reject_learns_principle_visible_in_api(api_client, live_service):
    from agent_core.live.runtime import now_kst
    t0 = now_kst() + timedelta(minutes=5)
    r = _post(api_client, live_service, {"source": "usage_snapshot", "item_key": "usage:gemini-prod:a",
                                         "at": t0.isoformat(), "payload": _abuse(t0, 40000)})
    assert r.status_code == 202
    aid = api_client.get("/v1/approvals").json()["approvals"][0]["id"]
    r = api_client.post(f"/v1/approvals/{aid}/reject", json={"message": "해커톤 시연 중이라 끊으면 안 됨"},
                        headers={"Idempotency-Key": "rj-1"})
    assert r.status_code == 200, r.text
    learning = r.json()["learning"]
    assert learning["ops"][0]["op"] == "add" and learning["outcome"] == "rejected_and_suppressed"
    pr = api_client.get("/v1/principles").json()
    assert len(pr["principles"]) == 1 and "학습한 원칙" in pr["memory"]
    rid = pr["principles"][0]["rule_id"]
    hist = api_client.get("/v1/profile/history").json()
    assert hist["learned"][0]["event"] == "ADD" and hist["learned"][0]["rule_id"] == rid
    evs = api_client.get("/v1/events").json()["events"]
    ev0 = next(e for e in evs if e["approval_id"] == aid)
    assert ev0["approval_status"] == "rejected" and ev0["learned_here"] == [rid] and ev0["learning"]["ops"]
    detail = api_client.get(f"/v1/events/{ev0['event_id']}").json()
    assert detail["learned_here"][0]["rule_id"] == rid and detail["approval"]["status"] == "rejected"
    assert "학습한 원칙" in api_client.get("/v1/profile/memory").json()["content"]
    ex = api_client.get("/v1/examples").json()["examples"]
    assert ex[0]["human"] == "reject"
    stream = [json.loads(l.split("data: ", 1)[1]) for l in api_client.get("/v1/stream?once=1").text.splitlines()
              if l.startswith("data: ")]
    assert any(d.get("rule_id") == rid for d in stream)
    # 억제 기간(프로필 A 1일)이 지난 뒤 같은 종류 사건: 폐기 대신 한도 낮추기 승인 요청
    live_service.runner.ledger.db.execute("UPDATE suppressions SET active=0")
    live_service.runner.ledger.db.commit()
    t1 = t0 + timedelta(minutes=1)
    _post(api_client, live_service, {"source": "usage_snapshot", "item_key": "usage:gemini-prod:b",
                                     "at": t1.isoformat(), "payload": _abuse(t1, 35000)})
    pend = api_client.get("/v1/approvals").json()["approvals"]
    assert pend[0]["tool"] == "set_spend_limit" and rid in pend[0]["context"]["principles_applied"]
    # 되돌리기(이유 필수, 멱등 키)
    assert api_client.post(f"/v1/principles/{rid}/revert", json={"reason": "x"}).status_code == 400
    bad = api_client.post(f"/v1/principles/{rid}/revert", json={"reason": ""}, headers={"Idempotency-Key": "rv-0"})
    assert bad.status_code == 409
    rv = api_client.post(f"/v1/principles/{rid}/revert", json={"reason": "시연 끝남"}, headers={"Idempotency-Key": "rv-1"})
    assert rv.status_code == 200 and rv.json()["principle"]["active"] is False
    assert [h["event"] for h in api_client.get("/v1/principles/history").json()["history"]] == ["ADD", "REVERT"]
    assert api_client.post("/v1/principles/L-99/disable", json={"reason": "x"},
                           headers={"Idempotency-Key": "rv-2"}).status_code == 404
    audit = [a["action"] for a in api_client.get("/v1/audit").json()["rows"]]
    assert "principle.add" in audit and "principle.revert" in audit
    assert api_client.get("/v1/usage").json()["meter"] is None


def test_live_supersede_pending_same_issue(api_client, live_service):
    from agent_core.live.runtime import now_kst
    t0 = now_kst() + timedelta(minutes=5)
    _post(api_client, live_service, {"source": "usage_snapshot", "item_key": "usage:gemini-prod:s1",
                                     "at": t0.isoformat(), "payload": _abuse(t0, 40000)})
    first = api_client.get("/v1/approvals").json()["approvals"][0]
    t1 = t0 + timedelta(hours=1)
    _post(api_client, live_service, {"source": "usage_snapshot", "item_key": "usage:gemini-prod:s2",
                                     "at": t1.isoformat(), "payload": _abuse(t1, 160000)})
    allr = {a["id"]: a for a in api_client.get("/v1/approvals?status=all").json()["approvals"]}
    pend = [a for a in allr.values() if a["status"] == "pending"]
    assert len(pend) == 1 and pend[0]["id"] != first["id"] and allr[first["id"]]["status"] == "superseded"
    assert pend[0]["thread_id"] == first["thread_id"]  # 같은 사안은 같은 스레드
    r = api_client.post(f"/v1/approvals/{pend[0]['id']}/approve", json={}, headers={"Idempotency-Key": "ap-s"})
    assert r.status_code == 200 and r.json()["executed"][0]["status"] == "sent"


def test_content_text_drops_thinking_blocks():
    from agent_core.case_agent import content_text
    blocks = [{"type": "thinking", "thinking": "", "signature": "abc"}, {"type": "text", "text": "다음 행동을 쓴다."}]
    assert content_text(blocks) == "다음 행동을 쓴다." and content_text("글") == "글"


def test_claude_records_have_cost_ledger():
    """제출 기록(out/claude-*)의 run_meta 에 토큰과 비용, 상한이 남는다."""
    for run in ("claude-A", "claude-B"):
        p = ROOT / "out" / run / "run_meta.json"
        if not p.exists():
            pytest.skip("Claude 실행 기록 없음")
        u = json.loads(p.read_text(encoding="utf-8"))["usage"]
        assert u["model"] == "claude-opus-5-5" and u["calls"] > 0 and 0 < u["cost_usd"] < u["budget"]["run_cap_usd"]
        assert u["budget"]["total_spent_after_usd"] <= u["budget"]["total_cap_usd"]
        assert set(u["by_stage"]) >= {"judge", "case", "reflect"}


def test_app_learning_route_and_proxy_allow():
    """화면 서버가 학습 전후 비교를 읽고, 원칙 API 를 감시 서버로 넘긴다."""
    import importlib, sys
    sys.path.insert(0, str(ROOT / "app"))
    server = importlib.import_module("server")
    assert server.LIVE_GET.match("/principles") and server.LIVE_GET.match("/principles/history")
    assert server.LIVE_GET.match("/examples") and server.LIVE_GET.match("/usage")
    assert server.LIVE_POST.match("/principles/L-1/revert") and server.LIVE_POST.match("/principles/L-1/disable")
    assert not server.LIVE_POST.match("/principles/L-1/delete")
    r = server.api_learning("offline")
    if not r["available"]:
        pytest.skip("학습 시나리오 기록 없음")
    assert r["summary"]["after"]["false_alarms"] < r["summary"]["before"]["false_alarms"]
    assert {p["rule_id"] for p in r["principles"]["principles"]} >= {"L-1", "L-2"}
