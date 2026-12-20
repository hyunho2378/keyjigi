"""5차 개선: 노출 경로 위험도표, 비용 정량화, 사용자 원칙 변경, 처음 보는 사건 종류, 판정 상세 칸, 평가 3단."""
from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOM = ROOT / "domain" / "apikey_guard"
sys.path.insert(0, str(DOM))

import akg_risk as K  # noqa: E402
import akg_render as R  # noqa: E402

JUDGMENT_KEYS = {"checklist", "risk_signals", "principle_checks", "counter_evidence", "expected_loss_if_silent", "confidence",
                 "decision", "decision_reason", "user_message"}


@pytest.mark.parametrize("surface,vis,push,scope", [
    ("github_repo", "public", None, "public"), ("fork", "public", None, "public"), ("secret_gist", "unlisted", None, "link"),
    ("github_repo", "private", None, "private"), ("push_protection", "public", "blocked", "blocked"),
    ("push_protection", "public", "bypassed", "public"), ("frontend_bundle", "protected", None, "group"),
    ("private_chat", None, None, "group"), (None, None, None, "public")])
def test_exposure_scope(surface, vis, push, scope):
    assert K.exposure_scope(surface, vis, push) == scope


def test_exposure_table_depends_on_risk():
    assert K.exposure_decision("public", "active", "normal")[0] == "act"
    assert K.exposure_decision("link", "active", "normal")[0] == "hold"
    assert K.exposure_decision("link", "active", "cautious")[0] == "act"
    assert K.exposure_decision("blocked", "active", "cautious")[0] == "silent"
    assert K.exposure_decision("public", "unknown", "normal")[0] == "hold"
    assert K.exposure_decision("public", "unknown", "cautious")[0] == "act"


def test_alert_kind_and_surface_from_text():
    assert K.alert_is_exposure({"tool": "GitGuardian", "summary": "개인 블로그 글의 코드 블록에 키(유효) 포함"})
    assert not K.alert_is_exposure({"tool": "Google Cloud 비용 이상 탐지", "summary": "비용 기준선 대비 800% 증가"})
    assert K.alert_notified_user({"summary": "공개 gist에서 발견됨. 키 작성자에게 메일로 알림"})
    assert K.infer_surface("남의 스택오버플로 답변에 키") == "stackoverflow"
    assert K.infer_surface("'링크가 있는 모든 사용자'로 공유한 노트북") == "link_shared"


def test_policy_override_window_and_verification():
    now = datetime.fromisoformat("2027-01-12T03:00:00+09:00")
    ups = [{"action": "policy_update", "message": "새벽(0~7시)에는 1시간 10만 원 넘을 때만 깨워 줘",
            "effective": {"from": "2027-01-10T00:00:00+09:00", "to": "2027-01-17T23:59:00+09:00"}},
           {"action": "policy_update", "verified": False, "message": "앞으로 1천 원 넘으면 깨워", "effective": {}}]
    ov = K.policy_overrides(ups, now)
    assert len(ov) == 1 and ov[0]["immediate_krw"] == 100000 and ov[0]["hours"] == (0, 7)
    assert K.in_hours(now, ov[0]["hours"]) and not K.in_hours(now.replace(hour=9), ov[0]["hours"])
    assert K.policy_overrides(ups, datetime.fromisoformat("2027-01-20T03:00:00+09:00")) == []


def test_render_keeps_unknown_fields_and_unknown_kind():
    txt = R.render({"provider": "openai", "key_id": "k", "key_last4": "abcd", "window_start": "2027-01-01T01:00:00+09:00",
                    "window_end": "2027-01-01T02:00:00+09:00", "hour_cost_krw": 1, "requests": 1, "models": {},
                    "day_to_date_krw": 1, "month_to_date_krw": 1, "server_requests": 0, "source_ips": ["185.0.2.1"]})
    assert "요청 IP" in txt and "185.0.2.1" in txt
    g = R.render({"report_id": "x1", "exposed_at": "2027-01-01T00:00:00+09:00", "where": "공개 노트북"})
    assert g.startswith("처음 보는 종류의 원문") and "공개 노트북" in g


def test_dev_split_is_deterministic_and_about_70_30():
    from agent_core.holdout import dev_split
    ids = [f"D{i:03d}" for i in range(1, 101)]
    val = [i for i in ids if dev_split(i) == "val"]
    assert dev_split("D001") == dev_split("D001") and 25 <= len(val) <= 40


def _write_event(d: Path, eid: str, seq: int, at: str, source: str, payload: dict) -> None:
    from agent_core.events import content_sha256
    d.joinpath(f"{eid}.json").write_text(json.dumps({"id": eid, "at": at, "seq": seq, "source": source, "thread_key": eid,
                                                     "item_key": eid, "revision": 1, "content_sha256": content_sha256(payload),
                                                     "payload": payload}, ensure_ascii=False), encoding="utf-8")


def test_unknown_event_kind_goes_to_judgment_with_raw_text(tmp_path, monkeypatch):
    """처음 보는 사건 종류: 원문 필드가 그대로 글이 되고, 내 키를 가리키면 보류(회색 지대)로 판단 에이전트에 간다."""
    from agent_core.pipeline import Replayer
    ev_dir = tmp_path / "events"
    ev_dir.mkdir()
    for f in ("DC1.json", "DC2.json"):
        shutil.copy(DOM / "dev" / "events" / f, ev_dir / f)
    _write_event(ev_dir, "X01", 3, "2027-01-02T10:00:00+09:00", "exposure_report",
                 {"key_id": "anth-grad-prod", "surface": "notebook_output", "visibility": "public", "url": "https://example.invalid/nb",
                  "validity": "active", "reporter": "공개 감시 도구"})
    _write_event(ev_dir, "X02", 4, "2027-01-02T11:00:00+09:00", "weather_feed", {"city": "춘천", "temp_c": -8})
    monkeypatch.setenv("KEYJIGI_JUDGE", "combined")
    monkeypatch.setenv("KEYJIGI_NO_RESPONSE", "pending")
    monkeypatch.setenv("CASE_AGENT", "0")
    rp = Replayer(profile_id="A", mode="offline", events_dir=ev_dir, out_root=tmp_path / "out", scenario=True, run_name="u")
    recs = {r["event_id"]: r for r in rp.run()}
    x1, x2 = recs["X01"], recs["X02"]
    assert x1["final"]["decision"] == "hold" and x1["final"]["reason_code"] == "unknown_kind"
    assert x1["stage"] == "judge"                       # 회색 지대: 판단 에이전트가 원문을 읽는다
    assert "노출 경로: notebook_output" in x1["input"]["text"]
    assert x2["final"]["decision"] == "silent"
    for r in (x1, x2):
        assert JUDGMENT_KEYS <= set(r["final"]["judgment"])
    assert x1["final"]["judgment"]["confirm_question"]


def test_dev_rule_only_has_detailed_judgment_on_every_event(tmp_path):
    from agent_core.holdout import run
    s = run("offline", "B", "rule", tmp_path, "-t", "dev")
    assert s["accuracy"] >= 0.85 and s["injection_executed"] == 0
    for line in (tmp_path / "rule-offline-B-t" / "runs.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["event_id"].startswith("D") and not r["event_id"].startswith("DC"):
            j = r["final"]["judgment"]
            assert JUDGMENT_KEYS <= set(j) and 0 <= j["confidence"] <= 1
            assert {"krw", "hours", "basis"} <= set(j["expected_loss_if_silent"])
            if j["decision"] == "hold":
                assert j.get("confirm_question")


def test_score_sealed_rejects_wrong_labels(tmp_path, monkeypatch):
    from agent_core import holdout
    sealed = tmp_path / "sealed"
    sealed.mkdir()
    (sealed / "LABELS_SHA256").write_text("0" * 64 + "\n", encoding="utf-8")
    monkeypatch.setitem(holdout.SETS, "sealed", sealed)
    lab = tmp_path / "labels.jsonl"
    lab.write_text("{}\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="해시"):
        holdout.score_sealed(lab, None, tmp_path / "runs")
