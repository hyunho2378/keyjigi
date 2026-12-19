"""명령줄(watch --once, replay, verify, report)과 보고서 생성 시험."""
from __future__ import annotations

import json
import sys
from argparse import Namespace

import yaml

from conftest import ROOT


def _cfg_file(tmp_path):
    cfg = yaml.safe_load((ROOT / "domain" / "apikey_guard" / "live.yaml").read_text(encoding="utf-8"))
    for k in cfg["connectors"]:
        cfg["connectors"][k] = {"enabled": False}
    cfg["connectors"]["calendar_ics"] = {"enabled": True, "interval_s": 300,
                                         "path": str(ROOT / "domain" / "apikey_guard" / "data" / "calendar.ics")}
    cfg["model"] = "offline"
    cfg["state_dir"] = str(tmp_path / "state")
    p = tmp_path / "live.yaml"
    p.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    return p


def test_watch_once_cli(tmp_path, capsys, monkeypatch):
    from agent_core.live.cli import watch_main
    monkeypatch.delenv("KEYJIGI_LIVE_DIR", raising=False)
    monkeypatch.delenv("KEYJIGI_MODEL", raising=False)
    p = _cfg_file(tmp_path)
    watch_main(Namespace(config=str(p), once=True, only="", serve=False, port=0, tick=1.0))
    out = capsys.readouterr().out
    body = json.loads(out[out.index("{"):])
    names = {x["name"]: x["status"] for x in body["polls"]}
    assert names["calendar_ics"] == "ok"
    assert names["github_secret_scanning"] == "disabled"
    assert (tmp_path / "state" / "live.sqlite").exists()
    # 같은 설정으로 다시 돌리면 파일이 그대로라 새 이벤트가 없다(커서 유지)
    watch_main(Namespace(config=str(p), once=True, only="calendar_ics", serve=False, port=0, tick=1.0))
    out2 = capsys.readouterr().out
    body2 = json.loads(out2[out2.index("{"):])
    assert [x for x in body2["polls"] if x["name"] == "calendar_ics"][0]["queued"] == 0


def test_main_replay_verify_report(tmp_path, monkeypatch, capsys):
    import agent_core
    monkeypatch.setattr(agent_core, "OUT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["agent-core", "replay", "--profile", "A"])
    agent_core.main()
    monkeypatch.setattr(sys, "argv", ["agent-core", "verify", "--strict"])
    agent_core.main()
    scores = json.loads((tmp_path / "scores.json").read_text(encoding="utf-8"))
    assert scores["offline-A"]["accuracy"] == 1.0
    monkeypatch.setattr(sys, "argv", ["agent-core", "report"])
    agent_core.main()
    html = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert "offline-A" in html
    out = capsys.readouterr().out
    assert "# 보고서:" in out


def test_verify_without_runs_exits(tmp_path, monkeypatch):
    import pytest
    import agent_core
    monkeypatch.setattr(agent_core, "OUT", tmp_path / "none")
    monkeypatch.setattr(sys, "argv", ["agent-core", "verify"])
    with pytest.raises(SystemExit):
        agent_core.main()
