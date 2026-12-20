"""로컬 API 방어(ASVS 5.0 V3.5 Origin, V4.1 헤더와 메서드, V2.4 자동화 차단, V13.3 비밀값 회전).

SecurityMiddleware(순수 ASGI, 가장 바깥) 순서
0. 클라이언트 주소: 루프백이 아니면 403
1. Host 검사: 127.0.0.1, localhost, [::1] 이 아니면 421. 브라우저가 evil.example 을 127.0.0.1 로 풀어 보내는
   DNS 리바인딩 요청은 Host 가 evil.example 이라 여기서 끝난다
2. Origin 과 Sec-Fetch-Site 검사: 허용 출처 밖이거나 cross-site 면 403(CSRF)
3. 상태를 바꾸는 요청은 Content-Type 이 application/json 이어야 한다(폼 전송 CSRF 차단)
4. 속도 제한: 클라이언트와 경로 묶음별 토큰 버킷. 넘으면 429 와 Retry-After
5. 본문 크기 제한: Content-Length 와 실제 받은 바이트 모두 센다. 넘으면 413
6. 보안 헤더: nosniff, frame 금지, CSP default-src 'none', no-referrer, no-store, CORP same-origin
7. 응답 DLP: JSON 과 SSE 응답 본문을 비밀값 규칙으로 다시 훑어 가린다(마지막 방어선)

TokenManager: 파일(0600) 토큰을 상수시간 비교로 확인하고, rotate() 로 원자적으로 바꾼다. 연속 인증 실패는 잠근다.
웹훅: HMAC-SHA256(<ts>.<본문>) 을 상수시간 비교하고, 서명 값을 nonce 로 저장해 같은 요청의 재전송을 409 로 막는다.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path

from ..masking import mask_text
from .state import SecurityDB
from .vault import _write_private

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}
DEFAULT_ORIGINS = {"http://127.0.0.1:7440", "http://localhost:7440", "http://127.0.0.1:5174", "http://localhost:5174"}
MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
SECURITY_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'; base-uri 'none'"),
    (b"referrer-policy", b"no-referrer"),
    (b"cross-origin-resource-policy", b"same-origin"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=(), interest-cohort=()"),
    (b"cache-control", b"no-store"),
]
SIG_WINDOW_S = 300
HEADER_TIMEOUT_S = 10.0   # 요청 머리글을 이 시간 안에 다 보내지 않으면 연결을 끊는다(느린 요청 차단)
BODY_TIMEOUT_S = 15.0     # 본문을 이 시간 안에 다 보내지 않으면 408


# ----- 토큰 -----
class TokenManager:
    def __init__(self, path: Path, env: str = "KEYJIGI_API_TOKEN", lock_after: int = 20, lock_s: float = 60.0):
        self.path, self.env = Path(path), env
        self.lock_after, self.lock_s = lock_after, lock_s
        self._cache: tuple[float, str] | None = None
        self._fails: dict[str, list[float]] = {}
        self._lock = threading.Lock()
        if not os.getenv(env) and not self.path.exists():
            _write_private(self.path, secrets.token_urlsafe(32).encode())

    def current(self) -> str:
        if os.getenv(self.env):
            return os.environ[self.env]
        st = self.path.stat()
        if (st.st_mode & 0o077) != 0:
            os.chmod(self.path, 0o600)
        if not self._cache or self._cache[0] != st.st_mtime_ns:
            self._cache = (st.st_mtime_ns, self.path.read_text(encoding="utf-8").strip())
        return self._cache[1]

    def check(self, presented: str, client: str = "") -> bool:
        """잠겨 있어도 비교는 한다. 잠금은 틀린 추측에만 429 를 주고, 올바른 토큰을 가진 주인은 막지 않는다
        (같은 루프백 주소의 다른 프로세스가 일부러 틀려 주인을 잠그는 공격 차단). 토큰은 256비트라 추측은 속도 제한으로 충분하다."""
        ok = bool(presented) and hmac.compare_digest(presented.encode(), self.current().encode())
        if not ok:
            with self._lock:
                self._fails.setdefault(client, []).append(time.time())
        return ok

    def locked(self, client: str) -> bool:
        now = time.time()
        with self._lock:
            f = [t for t in self._fails.get(client, []) if t > now - self.lock_s]
            self._fails[client] = f
            return len(f) >= self.lock_after

    def rotate(self) -> str:
        if os.getenv(self.env):
            raise RuntimeError(f"{self.env} 환경변수가 토큰을 정하고 있다. 환경변수를 바꿔 회전한다")
        new = secrets.token_urlsafe(32)
        _write_private(self.path, new.encode())
        self._cache = None
        return new


def secret_file(path: Path, env: str) -> str:
    """환경변수가 있으면 그 값, 없으면 0600 파일(처음엔 만든다)."""
    if os.getenv(env):
        return os.environ[env]
    if not path.exists():
        _write_private(path, secrets.token_urlsafe(32).encode())
    if path.stat().st_mode & 0o077:
        os.chmod(path, 0o600)
    return path.read_text(encoding="utf-8").strip()


# ----- 웹훅 서명 -----
def sign(secret: str, ts: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()


def verify_signature(secret: str, ts: str | None, body: bytes, sig: str | None, *, now: float | None = None,
                     window_s: int = SIG_WINDOW_S, nonces: SecurityDB | None = None) -> str:
    """'' 이면 통과. 아니면 거절 이유(missing, stale, bad_signature, replay)."""
    if not ts or not sig:
        return "missing"
    if not (ts.isascii() and ts.isdigit()) or len(ts) > 12:
        return "stale"
    now = time.time() if now is None else now
    if abs(now - int(ts)) > window_s:
        return "stale"
    if not (sig.isascii() and hmac.compare_digest(sign(secret, ts, body).encode(), sig.encode())):
        return "bad_signature"
    if nonces is not None and nonces.nonce_seen_or_add("wh:" + hashlib.sha256(sig.encode()).hexdigest(), 2 * window_s, now):
        return "replay"
    return ""


# ----- SSE 1회용 표 -----
class StreamTickets:
    """EventSource 는 머리글을 못 붙인다. 주소에 긴 수명 토큰 대신 60초 1회용 표를 쓴다."""

    def __init__(self, ttl_s: float = 60.0):
        self.ttl = ttl_s
        self._t: dict[str, float] = {}
        self._lock = threading.Lock()

    def issue(self) -> str:
        t = secrets.token_urlsafe(24)
        with self._lock:
            now = time.time()
            self._t = {k: v for k, v in self._t.items() if v > now}
            self._t[t] = now + self.ttl
        return t

    def redeem(self, t: str) -> bool:
        with self._lock:
            exp = self._t.pop(t, None) if t else None
        return bool(exp and exp > time.time())


# ----- 속도 제한 -----
class Bucket:
    def __init__(self, per_min: float, burst: int):
        self.rate, self.burst = per_min / 60.0, burst
        self.tokens, self.t = float(burst), time.monotonic()

    def take(self) -> float:
        now = time.monotonic()
        self.tokens = min(self.burst, self.tokens + (now - self.t) * self.rate)
        self.t = now
        if self.tokens >= 1:
            self.tokens -= 1
            return 0.0
        return (1 - self.tokens) / self.rate


RATE_CLASSES = {  # (분당, 순간 최대)
    "webhook": (60, 20),
    "decide": (30, 10),
    "mutate": (60, 20),
    "read": (600, 120),
    "keys": (10, 3),
}


def rate_class(method: str, path: str) -> str:
    if path.startswith("/v1/keys") and method in MUTATING:
        return "keys"
    if path == "/v1/events" and method == "POST":
        return "webhook"
    if path.startswith("/v1/approvals/") and method == "POST":
        return "decide"
    return "mutate" if method in MUTATING else "read"


def host_ok(host_header: str, extra: set[str]) -> bool:
    h = (host_header or "").strip().lower()
    if h.startswith("["):
        name = h[: h.find("]") + 1] if "]" in h else h
    else:
        name = h.rsplit(":", 1)[0] if h.count(":") == 1 else h
    return name in LOCAL_HOSTS or name in extra


class SecurityMiddleware:
    def __init__(self, app, *, origins: set[str] | None = None, extra_hosts: set[str] | None = None,
                 max_body: int = 256 * 1024, max_webhook_body: int = 1024 * 1024, rate_classes: dict | None = None,
                 on_block=None, allow_client=None):
        self.app = app
        self.allow_client = allow_client or (lambda h: h in LOCAL_HOSTS)
        self.origins = set(origins or DEFAULT_ORIGINS)
        self.extra_hosts = set(extra_hosts or ())
        self.max_body, self.max_webhook_body = max_body, max_webhook_body
        self.rate_classes = {**RATE_CLASSES, **(rate_classes or {})}
        self.buckets: dict[tuple, Bucket] = {}
        self.on_block = on_block
        self._lock = threading.Lock()

    async def _reject(self, send, status: int, error: str, extra_headers: list | None = None):
        body = json.dumps({"error": error}).encode()
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json; charset=utf-8"), (b"content-length", str(len(body)).encode()),
                                *SECURITY_HEADERS, *(extra_headers or [])]})
        await send({"type": "http.response.body", "body": body})

    def _block(self, scope, reason: str):
        if self.on_block:
            try:
                self.on_block(scope.get("path", ""), reason)
            # 기록 실패가 차단을 막지 않는다
            except Exception:  # noqa: BLE001  # nosec B110
                pass

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        hdr = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers") or []}
        method, path = scope["method"], scope["path"]
        client = (scope.get("client") or ("?", 0))[0]
        if not self.allow_client(client):
            self._block(scope, "client")
            return await self._reject(send, 403, "loopback_only")
        if not host_ok(hdr.get("host", ""), self.extra_hosts):
            self._block(scope, "host")
            return await self._reject(send, 421, "host_not_allowed")
        origin = hdr.get("origin")
        if origin is not None and origin not in self.origins:
            self._block(scope, "origin")
            return await self._reject(send, 403, "origin_not_allowed")
        if hdr.get("sec-fetch-site") == "cross-site":
            self._block(scope, "cross_site")
            return await self._reject(send, 403, "cross_site")
        if method in MUTATING and method != "DELETE":
            ct = hdr.get("content-type", "").split(";")[0].strip().lower()
            if ct and ct != "application/json":
                self._block(scope, "content_type")
                return await self._reject(send, 415, "json_only")
        rc = rate_class(method, path)
        per_min, burst = self.rate_classes[rc]
        with self._lock:
            b = self.buckets.setdefault((client, rc), Bucket(per_min, burst))
            wait = b.take()
        if wait > 0:
            self._block(scope, f"rate:{rc}")
            return await self._reject(send, 429, "rate_limited", [(b"retry-after", str(int(wait) + 1).encode())])
        limit = self.max_webhook_body if rc == "webhook" else self.max_body
        cl = hdr.get("content-length")
        if cl is not None and (not cl.isdigit() or int(cl) > limit):
            self._block(scope, "size")
            return await self._reject(send, 413, "body_too_large")

        guarded_receive = receive
        if method in MUTATING:  # 본문을 미리 다 받아 실제 바이트로 크기를 잔다(Content-Length 를 속이는 청크 전송 차단)
            chunks, received = [], 0
            deadline = time.monotonic() + BODY_TIMEOUT_S
            while True:
                try:
                    msg = await asyncio.wait_for(receive(), max(0.01, deadline - time.monotonic()))
                except asyncio.TimeoutError:
                    self._block(scope, "slow_body")
                    return await self._reject(send, 408, "request_timeout")
                if msg["type"] != "http.request":
                    return
                chunks.append(msg.get("body") or b"")
                received += len(chunks[-1])
                if received > limit:
                    self._block(scope, "size")
                    return await self._reject(send, 413, "body_too_large")
                if not msg.get("more_body"):
                    break
            body_all = b"".join(chunks)
            replayed = False

            async def guarded_receive():
                nonlocal replayed
                if not replayed:
                    replayed = True
                    return {"type": "http.request", "body": body_all, "more_body": False}
                return await receive()

        state = {"json": False, "sse": False, "masked": 0, "started": False, "buf": [], "start": None}

        async def guarded_send(msg):
            if msg["type"] == "http.response.start":
                heads = [(k, v) for k, v in msg.get("headers", []) if k.lower() not in {h for h, _ in SECURITY_HEADERS}]
                ct = next((v for k, v in heads if k.lower() == b"content-type"), b"")
                state["json"], state["sse"] = ct.startswith(b"application/json"), ct.startswith(b"text/event-stream")
                msg = {**msg, "headers": heads + SECURITY_HEADERS}
                if state["json"]:
                    state["start"] = msg  # 본문을 다 모은 뒤 길이를 고쳐 보낸다
                    return
                state["started"] = True
                return await send(msg)
            if msg["type"] == "http.response.body":
                body = msg.get("body", b"")
                if state["json"]:
                    state["buf"].append(body)
                    if msg.get("more_body"):
                        return
                    full = b"".join(state["buf"])
                    text = full.decode("utf-8", errors="replace")
                    clean = mask_text(text)
                    if clean != text:
                        full = clean.encode()
                        state["masked"] += 1
                    start = state["start"]
                    heads = [(k, v) for k, v in start["headers"] if k.lower() != b"content-length"]
                    heads.append((b"content-length", str(len(full)).encode()))
                    if state["masked"]:
                        heads.append((b"x-keyjigi-dlp", b"masked"))
                    state["started"] = True
                    await send({**start, "headers": heads})
                    return await send({"type": "http.response.body", "body": full})
                if state["sse"] and body:
                    body = mask_text(body.decode("utf-8", errors="replace")).encode()
                    msg = {**msg, "body": body}
            return await send(msg)

        await self.app(scope, guarded_receive, guarded_send)


def guarded_h11_protocol(header_timeout: float = HEADER_TIMEOUT_S):
    """uvicorn h11 프로토콜에 머리글 시한을 더한다. uvicorn 은 첫 요청 머리글을 기다리는 시한이 없어
    머리글을 끝내지 않는 연결(slowloris)이 계속 남는다. 연결과 각 응답 뒤에 시한을 걸고, 그때까지 요청이 시작되지
    않았으면 끊는다."""
    from uvicorn.protocols.http.h11_impl import H11Protocol

    class GuardedH11Protocol(H11Protocol):
        _hdr_timer = None

        def _arm(self):
            if self._hdr_timer is not None:
                self._hdr_timer.cancel()
            self._hdr_seen = (self.cycle, getattr(self.cycle, "response_complete", None))
            self._hdr_timer = self.loop.call_later(header_timeout, self._hdr_expired)

        def _hdr_expired(self):
            self._hdr_timer = None
            waiting = self.cycle is None or (self.cycle is self._hdr_seen[0] and self.cycle.response_complete)
            if waiting and not self.transport.is_closing():
                self.transport.close()

        def connection_made(self, transport):
            super().connection_made(transport)
            self._arm()

        def on_response_complete(self):
            super().on_response_complete()
            if not self.transport.is_closing():
                self._arm()

        def connection_lost(self, exc):
            if self._hdr_timer is not None:
                self._hdr_timer.cancel()
                self._hdr_timer = None
            super().connection_lost(exc)

    return GuardedH11Protocol
