"""키 생존 3상태 검증과 폐기 2단계 재검증. 등록한 내 키만, 읽기 전용 비용 0 엔드포인트만."""
from __future__ import annotations

import json

import pytest

from sechelp import ANTH_MODELS, GOOGLE_MODELS, OPENAI_MODELS, fake_key, register, sec_client, sec_service  # noqa: F401
from conftest import FakeTransport
from agent_core.security.liveness import ALIVE, DEAD, PROBES, UNKNOWN, LivenessChecker, classify
from agent_core.security.state import SecurityDB
from agent_core.security.vault import FileBackend, Vault, VaultError


def err(t: str, code: str = "", reason: str = "") -> bytes:
    e = {"type": t}
    if code:
        e["code"] = code
    if reason:
        e["details"] = [{"reason": reason}]
    return json.dumps({"error": e}).encode()


@pytest.mark.parametrize("provider,status,body,want", [
    ("anthropic", 200, b"{}", ALIVE),
    ("anthropic", 401, err("authentication_error"), DEAD),
    ("anthropic", 403, err("permission_error"), UNKNOWN),
    ("anthropic", 429, err("rate_limit_error"), UNKNOWN),
    ("anthropic", 529, err("overloaded_error"), UNKNOWN),
    ("anthropic", 400, err("invalid_request_error"), UNKNOWN),
    ("openai", 200, b"{}", ALIVE),
    ("openai", 401, err("invalid_request_error", "invalid_api_key"), DEAD),
    ("openai", 429, err("insufficient_quota"), UNKNOWN),
    ("openai", 500, b"oops", UNKNOWN),
    ("google", 200, b"{}", ALIVE),
    ("google", 400, json.dumps({"error": {"code": 400, "status": "INVALID_ARGUMENT",
                                          "details": [{"reason": "API_KEY_INVALID"}]}}).encode(), DEAD),
    ("google", 403, json.dumps({"error": {"status": "PERMISSION_DENIED"}}).encode(), UNKNOWN),
    ("google", None, b"", UNKNOWN),
])
def test_classify_three_states(provider, status, body, want):
    assert classify(provider, status, body)[0] == want


def test_probes_are_read_only_model_lists():
    for p in PROBES.values():
        assert p["url"].startswith("https://") and "/models" in p["url"]
        assert "messages" not in p["url"] and "completions" not in p["url"]


def _checker(tmp_path, routes, provider="anthropic"):
    v = Vault(tmp_path / "v", backend=FileBackend(tmp_path / "v" / "s"))
    key = fake_key(provider)
    v.add("mine", provider, bytearray(key.encode()), owner_confirmed=True)
    t = FakeTransport(routes)
    return LivenessChecker(v, SecurityDB(tmp_path / "sec.sqlite"), transport=t, sleep=lambda s: None), t, key


def test_alive_uses_get_and_header_only(tmp_path):
    chk, t, key = _checker(tmp_path, {ANTH_MODELS: [(200, {}, {"data": []})]})
    r = chk.check("mine")
    assert r.state == ALIVE and r.http_status == 200
    assert [c["method"] for c in t.calls] == ["GET"]
    assert t.calls[0]["url"].startswith(ANTH_MODELS) and key not in t.calls[0]["url"]
    assert t.calls[0]["headers"]["x-api-key"] == key
    assert key not in json.dumps(r.__dict__)


@pytest.mark.parametrize("provider,url,hdr", [("openai", OPENAI_MODELS, "Authorization"),
                                              ("google", GOOGLE_MODELS, "x-goog-api-key")])
def test_other_providers_endpoints(tmp_path, provider, url, hdr):
    chk, t, key = _checker(tmp_path, {url: [(401, {}, err("invalid_request_error", "invalid_api_key"))]}, provider)
    r = chk.check("mine")
    assert t.calls[0]["url"].startswith(url) and key in t.calls[0]["headers"][hdr]
    assert r.state in (DEAD, UNKNOWN)


def test_dead_and_unknown(tmp_path):
    chk, _, _ = _checker(tmp_path, {ANTH_MODELS: [(401, {}, err("authentication_error"))]})
    assert chk.check("mine").state == DEAD
    chk2, t2, _ = _checker(tmp_path / "b", {ANTH_MODELS: [(429, {"Retry-After": "0"}, err("rate_limit_error"))]})
    assert chk2.check("mine").state == UNKNOWN and len(t2.calls) == 3  # 읽기 GET 만 다시 시도한다
    chk3, _, _ = _checker(tmp_path / "c", {ANTH_MODELS: [ConnectionError("down")]})
    assert chk3.check("mine").state == UNKNOWN


def test_unregistered_or_foreign_keys_are_never_called(tmp_path):
    chk, t, _ = _checker(tmp_path, {ANTH_MODELS: [(200, {}, {})]})
    with pytest.raises(VaultError):
        chk.check("someone-elses-key")
    assert t.calls == []
    assert not hasattr(chk, "check_value")  # 값을 직접 받는 길이 없다


def test_revocation_accepted_is_not_confirmed_until_dead(tmp_path):
    chk, _, _ = _checker(tmp_path, {ANTH_MODELS: [(200, {}, {}), (200, {}, {}), (401, {}, err("authentication_error"))]})
    d = chk.record_revocation("mine", accepted=True, provider_status=202)
    assert d["stage"] == "revoke_requested" and d["confirmed_at"] is None
    d = chk.confirm_revocation("mine", attempts=1)
    assert d["stage"] == "revoke_pending_still_alive"  # 요청 수락 뒤에도 키가 살아 있음
    d = chk.confirm_revocation("mine", attempts=2, interval_s=0)
    assert d["stage"] == "revoked_confirmed" and d["confirmed_at"] and [c["state"] for c in d["checks"]] == [ALIVE, ALIVE, DEAD]


def test_revocation_unknown_stays_unconfirmed(tmp_path):
    chk, _, _ = _checker(tmp_path, {ANTH_MODELS: [(503, {"Retry-After": "0"}, b"")]})
    chk.record_revocation("mine", accepted=True)
    assert chk.confirm_revocation("mine", attempts=2, interval_s=0)["stage"] == "revoke_unconfirmed"
    chk.record_revocation("mine", accepted=False, provider_status=400)
    with pytest.raises(VaultError):
        chk.confirm_revocation("mine")


def test_api_key_endpoints(sec_service, sec_client, tmp_path):
    register(sec_service, "anth-me", "anthropic", fake_key(), tmp_path)
    keys = sec_client.get("/v1/keys").json()["keys"]
    assert [k["label"] for k in keys] == ["anth-me"] and "value" not in keys[0]
    r = sec_client.post("/v1/keys/anth-me/verify")
    assert r.status_code == 200 and r.json()["state"] == ALIVE
    assert sec_client.post("/v1/keys/nobody/verify").status_code == 404
    sec_service.transport_holder["t"] = FakeTransport({ANTH_MODELS: [(401, {}, err("authentication_error"))]})
    assert sec_client.post("/v1/keys/anth-me/revocation", json={"accepted": True, "provider_status": 200}).json()["stage"] == "revoke_requested"
    d = sec_client.post("/v1/keys/anth-me/revocation/confirm", json={"attempts": 1}).json()
    assert d["stage"] == "revoked_confirmed"
    acts = [a["action"] for a in sec_client.get("/v1/audit").json()["rows"]]
    assert {"key.verify", "key.revocation_requested", "key.revocation_checked"} <= set(acts)
    assert len(sec_client.get("/v1/keys/anth-me/checks").json()["checks"]) == 2
