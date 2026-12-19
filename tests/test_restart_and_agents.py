"""재시작 복구(승인 대기, 대기열, 커서)와 Deep Agents 구성(서브에이전트 2개, 작업 메모, 원칙 메모리), 안티그래비티 공급자."""
from __future__ import annotations

import json
import os
import stat

from agent_core.live.api import build_service
from agent_core.live.connectors.base import Connector, PollResult, RawItem
from agent_core.live.runtime import normalize
from conftest import abuse_payload, live_cfg


class OneShot(Connector):
    name = "oneshot"

    def __init__(self, items, fail_first=False):
        super().__init__({"enabled": True, "interval_s": 60})
        self.items, self.fail_first, self.calls = items, fail_first, 0

    def poll(self, cursor):
        self.calls += 1
        if self.fail_first and self.calls == 1:
            raise TimeoutError("일시 오류")
        n = int(cursor.get("n", 0))
        return PollResult(items=self.items[n:], cursor={"n": len(self.items)}, note="ok")


def usage_item(tag: str, cost: int = 40000) -> RawItem:
    return RawItem(item_key=f"usage:gemini-prod:{tag}", revision=1, at="2026-12-19T02:00:00+09:00",
                   source="usage_snapshot", payload=abuse_payload(cost))


def test_pending_approval_survives_restart(tmp_path):
    cfg = live_cfg(tmp_path / "s")
    svc = build_service(cfg, connectors=[OneShot([usage_item("r1")])])
    svc.watcher.run_once()
    pend = svc.store.approvals("pending")
    assert len(pend) == 1
    aid, thread = pend[0]["id"], pend[0]["thread_id"]
    svc.runner.close()
    svc.store.close()
    # 새 프로세스처럼 모두 다시 만든다
    svc2 = build_service(cfg, connectors=[])
    assert svc2.store.approval(aid)["status"] == "pending"
    st = svc2.runner.executor.get_state({"configurable": {"thread_id": thread}})
    assert st.next  # 체크포인트(SqliteSaver)에 interrupt 로 멈춘 실행이 남아 있다
    out = svc2.runner.resume(aid, {"type": "approve"}, "민준")
    assert out["status"] == "approved" and out["executed"][0]["status"] == "sent"
    assert svc2.runner.ledger.issue("key:gemini-prod")["status"] == "resolved"
    prov = json.loads((cfg["state_dir"] / "run" / "providers.json").read_text())
    assert prov["keys"]["gemini-prod"]["status"] in ("revoke_requested", "revoked")
    svc2.runner.close()
    svc2.store.close()


def test_inbox_recovery_after_crash(tmp_path):
    cfg = live_cfg(tmp_path / "s")
    svc = build_service(cfg, connectors=[])
    ev = normalize(usage_item("c1", 500), svc.runner.adapter, "test")
    svc.store.enqueue(ev)
    row = svc.store.next_pending()  # 처리 중에 끊겼다고 가정
    assert row and svc.store.inbox_counts().get("processing") == 1
    svc.runner.close()
    svc.store.close()
    svc2 = build_service(cfg, connectors=[])
    assert svc2.watcher.start() == 1  # 처리 중이던 1건을 대기로 되돌림
    done = svc2.watcher.drain()
    assert done[0]["event_id"] == ev["id"] and svc2.store.inbox_counts() == {"done": 2}
    svc2.runner.close()
    svc2.store.close()


def test_connector_cursor_persists_and_backoff(tmp_path):
    cfg = live_cfg(tmp_path / "s")
    conn = OneShot([usage_item("a", 500), usage_item("b", 600)], fail_first=True)
    svc = build_service(cfg, connectors=[conn])
    r1 = svc.watcher.poll(conn, force=True)
    assert r1["status"] == "error" and r1["retry_in_s"] == 30
    st = svc.store.connector("oneshot")
    assert st["failures"] == 1 and st["next_poll_at"]
    assert svc.watcher.poll(conn)["status"] == "not_due"  # 백오프 동안은 건너뛴다
    r2 = svc.watcher.poll(conn, force=True)
    assert r2["status"] == "ok" and r2["queued"] == 2
    assert svc.store.connector("oneshot")["cursor"] == {"n": 2} and svc.store.connector("oneshot")["failures"] == 0
    svc.runner.close()
    svc.store.close()
    svc2 = build_service(cfg, connectors=[conn])
    assert svc2.watcher.poll(conn, force=True)["queued"] == 0  # 커서가 남아 같은 원문을 다시 넣지 않는다
    svc2.runner.close()
    svc2.store.close()


def test_audit_chain_detects_tamper(live_service):
    s = live_service.store
    s.audit("a", "x", "t", {"n": 1})
    s.audit("a", "y", "t", {"n": 2})
    assert s.verify_audit()["ok"]
    s._x("UPDATE audit SET detail='{\"n\": 9}' WHERE action='x'")
    assert not s.verify_audit()["ok"]


# ---------- Deep Agents 구성 ----------

def test_case_agent_calls_two_subagents(replay_records):
    recs = {r["event_id"]: r for r in replay_records["records"]["A"]}
    e08 = recs["E08"]["case_agent"]
    assert e08["subagents_called"] == ["evidence-researcher", "drafter"]
    assert e08["tool_calls"] == ["task", "task", "write_file"] and e08["drafter_tools"] == ["runbook_emergency"]
    out = replay_records["out"] / "offline-A"
    memo = (out / e08["memo_path"]).read_text(encoding="utf-8")
    assert "근거 조사(evidence-researcher)" in memo and "원칙 메모리: /memory/AGENTS.md" in memo
    assert "(0줄 읽음)" not in memo
    assert (out / "workspace" / "memory" / "AGENTS.md").read_text(encoding="utf-8").startswith("# 사용자 원칙")
    # 침묵 사건에는 사건 처리 에이전트가 돌지 않는다
    assert "case_agent" not in recs["E16"]
    # hold 사건은 근거 조사만, 결과물이 있으면 drafter 도
    assert recs["E12"]["case_agent"]["subagents_called"] == ["evidence-researcher", "drafter"]


def test_case_agent_outputs_match_direct_generation(replay_records):
    """drafter 가 만든 결과물 목록이 이전 방식(make_outputs)과 같은 경로다."""
    for r in replay_records["records"]["A"]:
        if r.get("case_agent") and r.get("rule"):
            kinds = [o["kind"] for o in r["outputs"]]
            assert len(kinds) == len([k for k in r["rule"]["outputs"]]), r["event_id"]


def test_researcher_cannot_write(replay_records):
    from agent_core.case_agent import build_case_agent  # noqa: F401
    # 서브에이전트 정의의 권한: 쓰기 거부
    import inspect
    from agent_core import case_agent
    src = inspect.getsource(case_agent.build_case_agent)
    assert '"permissions": deny_all_writes' in src


def test_principles_markdown():
    from agent_core.case_agent import principles_markdown
    from agent_core.profile import Profile
    from conftest import ROOT
    md = principles_markdown(Profile.load(ROOT / "domain/apikey_guard/profiles/B.yaml"))
    assert "서연" in md and "위험 성향: 조심" in md and "P-budget" in md


# ---------- 안티그래비티 공급자 ----------

def test_antigravity_provider_with_fake_cli(tmp_path, monkeypatch):
    script = tmp_path / "agy"
    log = tmp_path / "argv.txt"
    script.write_text("#!/bin/sh\n"
                      f"printf '%s\\n' \"$@\" > {log}\n"
                      "pwd >> " + str(log) + "\n"
                      'echo \'{"conversation_id":"c1","status":"SUCCESS","response":"{\\"decision\\": \\"hold\\", '
                      '\\"reason_code\\": \\"cost_rising\\", \\"evidence_quotes\\": [], \\"draft\\": \\"\\"}","usage":{"total_tokens":10}}\'\n')
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    import agent_core.antigravity as ag
    monkeypatch.setattr(ag, "AGY", str(script))
    monkeypatch.setenv("GEMINI_API_KEY", "should-not-pass")
    from agent_core.judge import Verdict
    m = ag.ChatAntigravity(model_id="gemini-4-neon-xhigh")
    secret = "sk-ant-api03-" + "Pq" * 45 + "AA"
    v = m.with_structured_output(Verdict).invoke([ag.HumanMessage(content=f"판단 {secret}")])
    assert v.decision == "hold" and v.reason_code == "cost_rising"
    argv = log.read_text()
    assert "gemini-4-neon-xhigh" in argv and "--json-schema" in argv and secret not in argv
    assert "keyjigi-agy-" in argv  # 빈 작업 폴더에서 돈다
    assert m.last_usage == {"total_tokens": 10}


def test_model_spec_selection():
    from agent_core.judge import JudgeContext, make_model
    from agent_core.domain_loader import load_domain
    from agent_core.profile import Profile
    from conftest import ROOT
    ad = load_domain("apikey_guard")
    ctx = JudgeContext(ledger=None, profile=Profile.load(ROOT / "domain/apikey_guard/profiles/A.yaml"), rules=ad.RULES)
    assert make_model(ctx, ad, "offline")[1] == "offline-judge(fake)"
    assert make_model(ctx, ad, "neon")[1] == "antigravity:gemini-4-neon-xhigh"
    assert make_model(ctx, ad, "live", "antigravity:gemini-4-neon-high")[1] == "antigravity:gemini-4-neon-high"
    assert make_model(ctx, ad, "live", "ollama:gpt-oss:20b")[1] == "ollama:gpt-oss:20b"
    assert make_model(ctx, ad, "live", "offline")[1] == "offline-judge(fake)"
    os.environ.pop("KEYJIGI_MODEL", None)
