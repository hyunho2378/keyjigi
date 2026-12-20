"""로컬 API 방어: DNS 리바인딩, CSRF, 크기, 속도, 보안 헤더, 토큰 회전과 잠금, SSE 표, 웹훅 재전송, 응답 DLP."""
from __future__ import annotations

import hmac
import json
import time

import pytest
from fastapi.testclient import TestClient

from sechelp import fake_key, sec_client, sec_service  # noqa: F401
from conftest import abuse_payload
from agent_core.live.api import create_app, sign
from agent_core.security.http_guard import SECURITY_HEADERS, SecurityMiddleware, TokenManager, host_ok, verify_signature
from agent_core.security.state import SecurityDB


def test_dns_rebinding_host_rejected(sec_client):
    for bad in ("evil.example", "evil.example:7441", "127.0.0.1.nip.io", "localhost.evil.example", "0x7f000001", ""):
        r = sec_client.get("/v1/sources", headers={"Host": bad})
        assert r.status_code == 421, bad
    for good in ("127.0.0.1:7441", "localhost:7441", "[::1]:7441", "localhost"):
        assert host_ok(good, set()), good


def test_origin_and_fetch_site_block_csrf(sec_client):
    assert sec_client.get("/v1/sources", headers={"Origin": "https://evil.example"}).status_code == 403
    assert sec_client.get("/v1/sources", headers={"Origin": "http://127.0.0.1:7440"}).status_code == 200
    assert sec_client.get("/v1/sources", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    r = sec_client.post("/v1/profile/principles", content=b"label=x&change_reason=y",
                        headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert r.status_code == 415
    r = sec_client.post("/v1/profile/principles", content=b'{"label":"x"}', headers={"Content-Type": "text/plain"})
    assert r.status_code == 415


def test_body_size_limit(sec_client):
    big = b'{"label":"' + b"x" * (300 * 1024) + b'","change_reason":"r"}'
    assert sec_client.post("/v1/profile/principles", content=big,
                           headers={"Content-Type": "application/json"}).status_code == 413
    r = sec_client.post("/v1/profile/principles", content=big,
                        headers={"Content-Type": "application/json", "Content-Length": "10"})
    assert r.status_code in (400, 413)


def test_rate_limit(sec_service):
    sec_service.rate_classes = {"read": (60, 5)}
    c = TestClient(create_app(sec_service))
    c.headers.update({"Authorization": f"Bearer {sec_service.token}"})
    codes = [c.get("/v1/sources").status_code for _ in range(8)]
    assert codes[:5] == [200] * 5 and 429 in codes[5:]
    r = c.get("/v1/sources")
    assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1


def test_security_headers_on_every_response(sec_client):
    for r in (sec_client.get("/v1/health"), sec_client.get("/v1/sources"), sec_client.get("/v1/nope"),
              sec_client.get("/v1/sources", headers={"Authorization": "Bearer bad"})):
        for k, v in SECURITY_HEADERS:
            assert r.headers.get(k.decode()) == v.decode(), (r.request.url, k)


def test_docs_and_openapi_closed(sec_client):
    for p in ("/docs", "/redoc", "/openapi.json"):
        assert sec_client.get(p).status_code in (401, 404)


def test_token_rotation_invalidates_old(sec_service, sec_client):
    old = sec_service.token
    r = sec_client.post("/v1/security/token/rotate", json={})
    assert r.status_code == 200 and old not in r.text and sec_service.token not in r.text
    assert sec_client.get("/v1/sources").status_code == 401
    new = sec_service.token
    assert new != old
    assert sec_client.get("/v1/sources", headers={"Authorization": f"Bearer {new}"}).status_code == 200
    p = sec_service.cfg["state_dir"] / "api_token"
    assert oct(p.stat().st_mode & 0o777) == "0o600"


def test_token_compare_is_constant_time(tmp_path, monkeypatch):
    import agent_core.security.http_guard as hg
    used = []
    real = hmac.compare_digest
    monkeypatch.setattr(hg.hmac, "compare_digest", lambda a, b: used.append(1) or real(a, b))
    tm = TokenManager(tmp_path / "tok")
    assert tm.check(tm.current(), "c") and not tm.check("x" * 43, "c")
    assert len(used) == 2


def test_auth_failure_lockout(tmp_path):
    tm = TokenManager(tmp_path / "tok", lock_after=3, lock_s=60)
    for _ in range(3):
        assert not tm.check("wrong", "10.0.0.9")
    assert tm.locked("10.0.0.9")
    # 잠금은 틀린 추측만 막는다. 같은 루프백 주소를 쓰는 주인은 올바른 토큰으로 계속 들어온다(잠금 악용 차단)
    assert tm.check(tm.current(), "10.0.0.9") and not tm.check("wrong", "10.0.0.9")
    assert tm.check(tm.current(), "other")


def test_sse_ticket_single_use(sec_client):
    t = sec_client.post("/v1/stream/ticket").json()["ticket"]
    r = sec_client.get("/v1/stream", params={"once": 1, "ticket": t}, headers={"Authorization": ""})
    assert r.status_code == 200
    r = sec_client.get("/v1/stream", params={"once": 1, "ticket": t}, headers={"Authorization": ""})
    assert r.status_code == 401


def _post(client, svc, body, ts=None):
    raw = json.dumps(body).encode()
    ts = ts or str(int(time.time()))
    return client.post("/v1/events?sync=1", content=raw, headers={
        "X-Keyjigi-Timestamp": ts, "X-Keyjigi-Signature": sign(svc.webhook_secret, ts, raw), "Content-Type": "application/json"})


def test_webhook_replay_not_reprocessed(sec_service, sec_client):
    body = {"source": "usage_snapshot", "item_key": "usage:gemini-prod:replay", "payload": abuse_payload(500)}
    ts = str(int(time.time()))
    r1 = _post(sec_client, sec_service, body, ts)
    assert r1.status_code == 202 and r1.json()["queued"] == 1
    r2 = _post(sec_client, sec_service, body, ts)
    assert r2.json().get("replayed") is True and r2.json()["queued"] == 0
    acts = [a["action"] for a in sec_client.get("/v1/audit").json()["rows"]]
    assert "event.replayed" in acts


def test_verify_signature_reasons(tmp_path):
    db = SecurityDB(tmp_path / "s.sqlite")
    now = 1_800_000_000
    ts = str(now)
    sig = sign("k", ts, b"{}")
    assert verify_signature("k", ts, b"{}", sig, now=now, nonces=db) == ""
    assert verify_signature("k", ts, b"{}", sig, now=now, nonces=db) == "replay"
    assert verify_signature("k", ts, b"{ }", sig, now=now) == "bad_signature"
    assert verify_signature("k", str(now - 301), b"{}", sign("k", str(now - 301), b"{}"), now=now) == "stale"
    assert verify_signature("k", None, b"{}", sig, now=now) == "missing"
    assert verify_signature("k", "１２３", b"{}", sig, now=now) == "stale"  # 전각 숫자
    assert verify_signature("k", ts, b"{}", "sha256=" + "é" * 64, now=now) == "bad_signature"
    assert db.nonce_seen_or_add("n", 10, now=now) is False
    assert db.nonce_seen_or_add("n", 10, now=now + 11) is False  # 만료 뒤에는 지워진다


def test_response_dlp_masks_leaked_secret():
    key = fake_key()

    async def leaky(scope, receive, send):
        body = json.dumps({"oops": key}).encode()
        await send({"type": "http.response.start", "status": 200,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})
    c = TestClient(SecurityMiddleware(leaky, extra_hosts={"testserver"}, allow_client=lambda h: True))
    r = c.get("/")
    assert key not in r.text and "[가림:" in r.text and r.headers["x-keyjigi-dlp"] == "masked"
    assert int(r.headers["content-length"]) == len(r.content)


@pytest.mark.parametrize("client", ["10.0.0.5", "192.168.0.2", "8.8.8.8"])
def test_non_loopback_client_rejected(client):
    async def app(scope, receive, send):
        raise AssertionError("도달하면 안 된다")
    mw = SecurityMiddleware(app)
    sent = []

    async def send(m):
        sent.append(m)

    async def receive():
        return {"type": "http.request", "body": b""}
    import asyncio
    asyncio.run(mw({"type": "http", "method": "GET", "path": "/v1/sources", "headers": [(b"host", b"127.0.0.1:7441")],
                    "client": (client, 5555)}, receive, send))
    assert sent[0]["status"] == 403
