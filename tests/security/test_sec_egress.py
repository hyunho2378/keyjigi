"""커넥터 아웃바운드 SSRF 차단: https 와 허용 호스트, 공인 IP 고정, 리다이렉트 재검사, 자격증명 전달 차단."""
from __future__ import annotations

import socket
import urllib.request

import pytest

from agent_core.live.http import HostNotAllowed, HttpClient
from agent_core.security.egress import EgressBlocked, RecheckRedirect, check_url, ip_is_public, resolve_public

ALLOWED = {"api.anthropic.com", "api.github.com"}


@pytest.mark.parametrize("url", [
    "http://api.anthropic.com/v1/models",
    "https://api.anthropic.com:8443/v1/models",
    "https://user:pw@api.anthropic.com/v1/models",
    "https://api.anthropic.com@evil.example/",
    "https://evil.example/",
    "https://api.anthropic.com.evil.example/",
    "https://127.0.0.1/",
    "https://[::1]/",
    "file:///etc/passwd",
    "gopher://api.anthropic.com/",
    "https://169.254.169.254/latest/meta-data/",
    "https://api.anthropic.com:99999/",
])
def test_check_url_blocks(url):
    with pytest.raises(EgressBlocked):
        check_url(url, ALLOWED)


def test_check_url_allows_exact_host():
    assert check_url("https://API.anthropic.com./v1/models", ALLOWED) == "api.anthropic.com"


@pytest.mark.parametrize("ip,public", [
    ("127.0.0.1", False), ("10.1.2.3", False), ("172.16.0.1", False), ("192.168.1.1", False),
    ("169.254.169.254", False), ("100.64.0.1", False), ("0.0.0.0", False), ("::1", False), ("fe80::1%en0", False),
    ("fc00::1", False), ("::ffff:127.0.0.1", False), ("224.0.0.1", False), ("8.8.8.8", True), ("2606:4700::1111", True),
])
def test_ip_classification(ip, public):
    assert ip_is_public(ip) is public


def _resolver(*ips):
    def r(host, port, type=0):
        return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in ips]
    return r


def test_dns_rebinding_to_private_blocked():
    with pytest.raises(EgressBlocked):
        resolve_public("api.anthropic.com", 443, _resolver("160.79.104.10", "127.0.0.1"))
    with pytest.raises(EgressBlocked):
        resolve_public("api.anthropic.com", 443, _resolver("169.254.169.254"))
    assert resolve_public("api.anthropic.com", 443, _resolver("160.79.104.10")) == ["160.79.104.10"]


def test_redirect_rechecked_and_credentials_dropped():
    h = RecheckRedirect(ALLOWED)
    req = urllib.request.Request("https://api.github.com/a", headers={"Authorization": "Bearer t"})
    with pytest.raises(EgressBlocked):
        h.redirect_request(req, None, 302, "Found", {}, "https://evil.example/steal")
    with pytest.raises(EgressBlocked):
        h.redirect_request(req, None, 302, "Found", {}, "http://api.github.com/a")
    new = h.redirect_request(req, None, 302, "Found", {}, "https://api.anthropic.com/b")
    assert new is not None and "Authorization" not in new.headers


def test_http_client_enforces_before_transport():
    calls = []
    c = HttpClient("t", allowed_hosts=set(ALLOWED), transport=lambda *a: calls.append(a), sleep=lambda s: None)
    for u in ("http://api.github.com/x", "https://evil.example/", "https://u@api.github.com/"):
        with pytest.raises(HostNotAllowed):
            c.get(u)
    assert calls == []


def test_default_transport_is_pinned(monkeypatch):
    from agent_core.security import egress
    monkeypatch.setattr(egress.PinnedHTTPSConnection, "resolver", staticmethod(_resolver("10.0.0.7")))
    c = HttpClient("t", allowed_hosts={"api.github.com"}, sleep=lambda s: None, max_retries=0)
    with pytest.raises((EgressBlocked, OSError)) as e:
        c.get("https://api.github.com/zen")
    assert "사설" in str(e.value) or isinstance(e.value, EgressBlocked) or "EgressBlocked" in repr(e.value)
