"""커넥터 아웃바운드 통제(SSRF 차단). ASVS 5.0 V4.2.5, V13.2.4, V13.2.5 를 따른다.

1. 주소 검사(check_url): https 만, 사용자 정보(user@) 금지, 443 포트만, 호스트는 허용 목록과 정확히 같아야 한다.
2. 공인 IP 고정(PinnedHTTPSConnection): 연결 직전에 DNS 를 풀어 모든 주소가 공인(global)인지 보고, 확인한 IP 로
   소켓을 연다. TLS SNI 와 인증서 검사는 원래 호스트 이름으로 한다. 검사와 연결 사이에 DNS 가 바뀌는 공격(리바인딩)을 막는다.
3. 리다이렉트 재검사(RecheckRedirect): 3xx 마다 새 주소를 1과 같은 규칙으로 다시 보고, 3번 넘게 따라가지 않는다.
"""
from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
import urllib.error
import urllib.request
from urllib.parse import urlsplit

MAX_REDIRECTS = 3


class EgressBlocked(Exception):
    pass


def check_url(url: str, allowed_hosts: set[str]) -> str:
    try:
        u = urlsplit(url)
        port = u.port
    except ValueError as e:
        raise EgressBlocked(f"주소 해석 실패: {e}") from None
    if u.scheme != "https":
        raise EgressBlocked(f"https 가 아님({u.scheme})")
    if u.username is not None or u.password is not None or "@" in u.netloc:
        raise EgressBlocked("주소에 사용자 정보가 있다")
    if port not in (None, 443):
        raise EgressBlocked(f"허용하지 않는 포트 {port}")
    host = (u.hostname or "").lower().rstrip(".")
    if not host or host not in {h.lower() for h in allowed_hosts}:
        raise EgressBlocked(f"{host or '(빈 호스트)'} 는 허용 목록 밖")
    return host


NAT64 = (ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("64:ff9b:1::/48"))
V4COMPAT = ipaddress.ip_network("::/96")


def embedded_v4(a: ipaddress.IPv6Address) -> list[ipaddress.IPv4Address]:
    """IPv6 주소 안에 실린 IPv4(매핑, 호환, NAT64, 6to4, Teredo). 사설 IPv4 를 IPv6 표기로 감춘 우회를 푼다."""
    out = []
    if a.ipv4_mapped:
        out.append(a.ipv4_mapped)
    if a in V4COMPAT or any(a in n for n in NAT64):
        out.append(ipaddress.IPv4Address(int(a) & 0xFFFFFFFF))
    if a.sixtofour:
        out.append(a.sixtofour)
    if a.teredo:
        out.extend(a.teredo)
    return out


def _v_public(a) -> bool:
    return a.is_global and not (a.is_private or a.is_loopback or a.is_link_local or a.is_multicast
                                or a.is_reserved or a.is_unspecified)


def ip_is_public(ip: str) -> bool:
    a = ipaddress.ip_address(ip.split("%")[0])
    if isinstance(a, ipaddress.IPv6Address):
        inner = embedded_v4(a)
        if inner:
            return all(_v_public(x) for x in inner) and not (a.ipv4_mapped is None and a in V4COMPAT)
    return _v_public(a)


def resolve_public(host: str, port: int = 443, resolver=socket.getaddrinfo) -> list[str]:
    try:
        infos = resolver(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise EgressBlocked(f"DNS 실패 {host}: {e}") from None
    ips = sorted({i[4][0] for i in infos})
    if not ips:
        raise EgressBlocked(f"{host} 주소 없음")
    bad = [ip for ip in ips if not ip_is_public(ip)]
    if bad:
        raise EgressBlocked(f"{host} 가 사설 또는 예약 주소로 풀림({len(bad)}개)")
    return ips


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    resolver = staticmethod(socket.getaddrinfo)

    def connect(self):
        ips = resolve_public(self.host, self.port or 443, self.resolver)
        last: Exception | None = None
        for ip in ips:
            try:
                sock = socket.create_connection((ip, self.port or 443), self.timeout)
                break
            except OSError as e:
                last = e
        else:
            raise last or OSError("연결 실패")
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self):
        super().__init__(context=ssl.create_default_context())

    def https_open(self, req):
        return self.do_open(PinnedHTTPSConnection, req, context=self._context)


class RecheckRedirect(urllib.request.HTTPRedirectHandler):
    max_redirections = MAX_REDIRECTS

    def __init__(self, allowed_hosts: set[str]):
        self.allowed = allowed_hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl, self.allowed)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urlsplit(newurl).hostname != urlsplit(req.full_url).hostname:
            for h in ("Authorization", "X-api-key", "X-goog-api-key"):  # 다른 호스트로는 자격증명을 넘기지 않는다
                new.headers.pop(h, None)
                new.unredirected_hdrs.pop(h, None)
        return new


def build_opener(allowed_hosts: set[str]) -> urllib.request.OpenerDirector:
    op = urllib.request.OpenerDirector()
    for h in (PinnedHTTPSHandler(), RecheckRedirect(allowed_hosts), urllib.request.HTTPErrorProcessor(),
              urllib.request.HTTPDefaultErrorHandler(), urllib.request.UnknownHandler()):
        op.add_handler(h)
    return op


def safe_transport(allowed_hosts: set[str]):
    """HttpClient 의 transport 규약(method, url, headers, timeout) → Response 를 따르는 SSRF 차단 전송기."""
    from ..live.http import Response
    opener = build_opener(set(allowed_hosts))

    def transport(method: str, url: str, headers: dict, timeout: float):
        check_url(url, allowed_hosts)
        req = urllib.request.Request(url, method=method, headers=headers)
        try:
            # check_url 과 공인 IP 고정 뒤
            with opener.open(req, timeout=timeout) as r:  # nosec B310
                return Response(r.status, dict(r.headers.items()), r.read(5_000_001)[:5_000_000], r.geturl())
        except urllib.error.HTTPError as e:
            return Response(e.code, dict(e.headers.items()) if e.headers else {}, e.read(1_000_000) if e.fp else b"", url)
    return transport
