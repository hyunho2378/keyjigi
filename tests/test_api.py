"""실시간 백엔드 API: 인증, 로컬 전용, 웹훅 HMAC, 승인 큐(멱등 키, 감사 로그), 프로필 원칙 CRUD, 소스 상태, SSE."""
from __future__ import annotations

import json
import time

from agent_core.live.api import sign
from conftest import abuse_payload


def post_event(client, svc, body: dict, ts: str | None = None, secret: str | None = None, sync: bool = True):
    raw = json.dumps(body, ensure_ascii=False).encode()
    ts = ts or str(int(time.time()))
    sig = sign(secret or svc.webhook_secret, ts, raw)
    return client.post("/v1/events" + ("?sync=1" if sync else ""), content=raw,
                       headers={"X-Keyjigi-Timestamp": ts, "X-Keyjigi-Signature": sig, "Content-Type": "application/json"})


def make_pending(client, svc) -> str:
    r = post_event(client, svc, {"source": "usage_snapshot", "item_key": "usage:gemini-prod:t1", "payload": abuse_payload()})
    assert r.status_code == 202, r.text
    pend = client.get("/v1/approvals").json()["approvals"]
    assert len(pend) == 1
    return pend[0]["id"]


def test_health_without_auth(api_client):
    r = api_client.get("/v1/health", headers={"Authorization": ""})
    assert r.status_code == 200 and r.json()["ok"]


def test_auth_required(api_client):
    assert api_client.get("/v1/sources", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert api_client.get("/v1/sources", headers={"Authorization": ""}).status_code == 401
    assert api_client.get("/v1/sources").status_code == 200


def test_loopback_only(live_service):
    from fastapi.testclient import TestClient
    from agent_core.live.api import create_app
    live_service.testing = False  # testclient 호스트도 막힌다(실서비스와 같은 조건)
    c = TestClient(create_app(live_service))
    assert c.get("/v1/health").status_code == 403


def test_token_file_permissions(live_service):
    import os
    p = live_service.cfg["state_dir"] / "api_token"
    assert p.exists() and oct(os.stat(p).st_mode & 0o777) == "0o600"


def test_webhook_signature_checks(api_client, live_service):
    body = {"source": "usage_snapshot", "payload": abuse_payload(500)}
    assert post_event(api_client, live_service, body, secret="wrong").status_code == 401
    assert post_event(api_client, live_service, body, ts=str(int(time.time()) - 3600)).status_code == 401
    r = api_client.post("/v1/events", content=b"{}")
    assert r.status_code == 401
    assert post_event(api_client, live_service, {"source": "nope", "payload": {}}).status_code == 400
    audit = api_client.get("/v1/audit").json()
    assert any(a["action"] == "event.rejected" for a in audit["rows"])


def test_webhook_event_through_pipeline_and_dedupe(api_client, live_service):
    body = {"source": "usage_snapshot", "item_key": "usage:gemini-prod:x", "payload": abuse_payload(500)}
    r = post_event(api_client, live_service, body)
    assert r.json()["queued"] == 1
    r2 = post_event(api_client, live_service, body)
    assert r2.json()["queued"] == 0  # 같은 item_key, revision 은 1번만
    ev = api_client.get("/v1/events").json()["events"]
    assert ev[0]["source"] == "usage_snapshot"
    detail = api_client.get(f"/v1/events/{ev[0]['event_id']}").json()
    assert detail["final"]["decision"] in ("silent", "hold")


def test_approval_approve_idempotent(api_client, live_service):
    aid = make_pending(api_client, live_service)
    a = api_client.get(f"/v1/approvals/{aid}").json()
    assert a["tool"] == "revoke_key" and a["args"]["key_id"] == "gemini-prod" and a["status"] == "pending"
    assert api_client.post(f"/v1/approvals/{aid}/approve", json={}).status_code == 400  # 멱등 키 필수
    h = {"Idempotency-Key": "k-1"}
    r1 = api_client.post(f"/v1/approvals/{aid}/approve", json={"actor": "민준"}, headers=h)
    assert r1.status_code == 200 and r1.json()["status"] == "approved"
    assert [x["status"] for x in r1.json()["executed"]] == ["sent"]
    r2 = api_client.post(f"/v1/approvals/{aid}/approve", json={"actor": "민준"}, headers=h)
    assert r2.status_code == 200 and r2.headers.get("Idempotent-Replayed") == "true" and r2.json() == r1.json()
    assert api_client.post(f"/v1/approvals/{aid}/approve", json={"actor": "다른"}, headers=h).status_code == 409
    r3 = api_client.post(f"/v1/approvals/{aid}/reject", json={}, headers={"Idempotency-Key": "k-2"})
    assert r3.status_code == 409  # 이미 처리됨
    outbox = (live_service.runner.out / "outbox.jsonl").read_text().splitlines()
    assert len(outbox) == 1
    audit = api_client.get("/v1/audit").json()
    assert audit["chain"]["ok"] and any(x["action"] == "approval.approve" and x["actor"] == "민준" for x in audit["rows"])


def test_approval_edit_and_reject(api_client, live_service):
    aid = make_pending(api_client, live_service)
    bad = api_client.post(f"/v1/approvals/{aid}/edit", json={"args": {"key_id": "other-key"}}, headers={"Idempotency-Key": "e0"})
    assert bad.status_code == 409  # 허용 목록 밖 대상
    bad2 = api_client.post(f"/v1/approvals/{aid}/edit", json={"args": {"unknown": "x"}}, headers={"Idempotency-Key": "e1"})
    assert bad2.status_code == 409
    ok = api_client.post(f"/v1/approvals/{aid}/edit", json={"args": {"reason": "직접 고친 사유"}}, headers={"Idempotency-Key": "e2"})
    assert ok.status_code == 200 and ok.json()["status"] == "edited"
    assert ok.json()["executed"][0]["args"]["reason"] == "직접 고친 사유"


def test_reject_creates_suppression(api_client, live_service):
    aid = make_pending(api_client, live_service)
    r = api_client.post(f"/v1/approvals/{aid}/reject", json={"message": "시연 중"}, headers={"Idempotency-Key": "r1"})
    assert r.status_code == 200 and r.json()["status"] == "rejected" and r.json()["suppression"]["action"] == "revoke_key"
    assert live_service.runner.ledger.issue("key:gemini-prod")["status"] == "suppressed"
    assert api_client.get("/v1/approvals?status=all").json()["approvals"][0]["status"] == "rejected"


def test_unknown_approval_404(api_client):
    assert api_client.get("/v1/approvals/none").status_code == 404
    assert api_client.post("/v1/approvals/none/approve", json={}, headers={"Idempotency-Key": "z"}).status_code == 404


def test_profile_principles_crud_versions(api_client, live_service):
    p0 = api_client.get("/v1/profile").json()
    assert p0["version"] == 1
    assert api_client.post("/v1/profile/principles", json={"label": "x"}).status_code == 400  # 이유 없음
    r = api_client.post("/v1/profile/principles", json={"id": "P-night", "type": "note", "label": "새벽 3시 이후 알림은 짧게",
                                                         "reason": "잠을 깨면 다시 자기 어렵다", "change_reason": "시험 기간"})
    assert r.status_code == 200 and r.json()["version"] == 2
    assert api_client.post("/v1/profile/principles", json={"id": "P-night", "label": "x", "change_reason": "c"}).status_code == 409
    r = api_client.put("/v1/profile/principles/P-night", json={"label": "새벽 2시 이후 알림은 짧게", "change_reason": "2시로 당김"})
    assert r.json()["version"] == 3
    hist = api_client.get("/v1/profile/history").json()["versions"]
    assert [h["version"] for h in hist] == [3, 2, 1] and hist[0]["reason"] == "2시로 당김"
    assert hist[0]["change"]["before"]["label"] == "새벽 3시 이후 알림은 짧게"
    mem = api_client.get("/v1/profile/memory").json()["content"]
    assert "새벽 2시 이후 알림은 짧게" in mem  # 원칙 메모리(AGENTS.md)에 곧바로 들어간다
    r = api_client.delete("/v1/profile/principles/P-night", params={"change_reason": "시험 끝"})
    assert r.json()["version"] == 4
    assert api_client.delete("/v1/profile/principles/P-night", params={"change_reason": "x"}).status_code == 404
    r = api_client.patch("/v1/profile/settings", json={"inaction_hours": 6, "change_reason": "경보 대응 빠르게"})
    assert r.json()["profile"]["inaction_hours"] == 6 and live_service.runner.profile.data["inaction_hours"] == 6
    assert api_client.patch("/v1/profile/settings", json={"user": {}, "change_reason": "x"}).status_code == 400
    r = api_client.post("/v1/profile/rollback/1", json={"change_reason": "처음으로"})
    assert r.json()["profile"]["inaction_hours"] == 12


def test_profile_change_affects_engine(api_client, live_service):
    """즉시 알림 비율을 낮추면 같은 비용이 개입으로 바뀐다(원칙이 판정에 바로 들어간다)."""
    body = {"source": "usage_snapshot", "item_key": "usage:gemini-prod:p1", "payload": abuse_payload(6000)}
    post_event(api_client, live_service, body)
    first = api_client.get("/v1/events").json()["events"][0]
    assert first["decision"] == "hold"
    b = dict(live_service.runner.profile.data["budget"], immediate_ratio=0.1)
    api_client.patch("/v1/profile/settings", json={"budget": b, "change_reason": "기준 5천 원으로"})
    p = abuse_payload(6000)
    p["window_start"], p["window_end"] = "2026-12-19T03:00:00+09:00", "2026-12-19T04:00:00+09:00"
    post_event(api_client, live_service, {"source": "usage_snapshot", "item_key": "usage:gemini-prod:p2", "payload": p})
    assert api_client.get("/v1/events").json()["events"][0]["decision"] == "act"


def test_sources_status(api_client, live_service):
    from agent_core.live.connectors.calendar_ics import CalendarICS
    c = CalendarICS({"path": "/nonexistent.ics"})
    live_service.watcher.connectors.append(c)
    live_service.watcher.by_name[c.name] = c
    live_service.watcher.sync_status()
    s = api_client.get("/v1/sources").json()
    row = next(x for x in s["sources"] if x["name"] == "calendar_ics")
    assert row["status"] == "disabled" and ".ics" in row["reason"] and "cursor" not in row
    assert api_client.post("/v1/sources/calendar_ics/poll").json()["status"] == "disabled"
    assert api_client.post("/v1/sources/nope/poll").status_code == 404


def test_sse_stream(api_client, live_service):
    make_pending(api_client, live_service)
    t = api_client.post("/v1/stream/ticket").json()["ticket"]
    r = api_client.get("/v1/stream", params={"once": 1, "ticket": t}, headers={"Authorization": ""})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    text = r.text
    assert "event: decision" in text and "event: approval_requested" in text
    last = max(int(l[4:]) for l in text.splitlines() if l.startswith("id: "))
    r2 = api_client.get("/v1/stream", params={"once": 1, "after": last})
    assert "event:" not in r2.text
    assert api_client.get("/v1/stream", params={"once": 1, "token": "bad"}, headers={"Authorization": ""}).status_code == 401
    # 긴 수명 토큰은 주소로 받지 않는다(1회용 표만)
    assert api_client.get("/v1/stream", params={"once": 1, "token": live_service.token},
                          headers={"Authorization": ""}).status_code == 401


def test_raw_ledger_and_inbox(api_client, live_service):
    make_pending(api_client, live_service)
    raw = api_client.get("/v1/ledger/raw").json()["entries"]
    assert raw and len(raw[0]["raw_sha256"]) == 64
    inbox = api_client.get("/v1/inbox").json()
    assert inbox["counts"].get("done", 0) >= 1
