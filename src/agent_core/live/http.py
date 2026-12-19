"""커넥터용 HTTP 읽기 클라이언트: 호스트 허용 목록, 속도 제한, 재시도와 지수 백오프, 조건부 요청(ETag).

- 허용 목록 밖 호스트, https 아닌 주소, 443 밖 포트, 사용자 정보가 든 주소는 요청 전에 막는다(security.egress.check_url).
- 실제 전송은 security.egress.safe_transport: 연결 직전 DNS 결과가 모두 공인 IP 인지 보고 그 IP 로 고정해 연결하며,
  리다이렉트마다 같은 검사를 다시 한다(SSRF, DNS 리바인딩 차단).
- 읽기(GET)만 한다. 쓰기 메서드는 이 클라이언트에 없다.
- 429와 5xx, 연결 오류는 Retry-After 와 X-RateLimit-Reset 을 따르고, 없으면 지수 백오프(지터 포함)로 다시 시도한다.
- 시험에서는 transport 를 바꿔 끼워 녹화한 응답을 돌려준다.
"""
from __future__ import annotations

import random
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from urllib.parse import urlparse

DEFAULT_ALLOWED_HOSTS = {
    "api.github.com",
    "api.openai.com",
    "api.anthropic.com",
    "developers.openai.com",
    "platform.openai.com",
    "platform.claude.com",
    "docs.anthropic.com",
    "docs.claude.com",
    "ai.google.dev",
    "aistudio.google.com",
}


class HostNotAllowed(Exception):
    pass


class HttpError(Exception):
    def __init__(self, status: int, body: str = "", headers: dict | None = None):
        super().__init__(f"HTTP {status}")
        self.status, self.body, self.headers = status, body, headers or {}


@dataclass
class Response:
    status: int
    headers: dict
    body: bytes
    url: str = ""
    attempts: int = 1

    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    def json(self):
        import json
        return json.loads(self.body or b"null")

    def header(self, name: str, default: str = "") -> str:
        low = {k.lower(): v for k, v in self.headers.items()}
        return low.get(name.lower(), default)


class RateLimiter:
    """토큰 버킷. rate_per_min 개를 1분에 고르게 쓴다."""

    def __init__(self, rate_per_min: float, burst: int = 3, clock=time.monotonic, sleep=time.sleep):
        self.rate = rate_per_min / 60.0
        self.burst = burst
        self.tokens = float(burst)
        self.t = clock()
        self.clock, self.sleep = clock, sleep
        self.lock = threading.Lock()
        self.waited_s = 0.0

    def acquire(self) -> float:
        with self.lock:
            now = self.clock()
            self.tokens = min(self.burst, self.tokens + (now - self.t) * self.rate)
            self.t = now
            if self.tokens >= 1:
                self.tokens -= 1
                return 0.0
            wait = (1 - self.tokens) / self.rate
            self.sleep(wait)
            self.waited_s += wait
            self.tokens = 0.0
            self.t = self.clock()
            return wait


def urllib_transport(method: str, url: str, headers: dict, timeout: float) -> Response:
    """기본 허용 목록으로 만든 SSRF 차단 전송기(이전 이름을 그대로 둔다)."""
    from ..security.egress import safe_transport
    return safe_transport(set(DEFAULT_ALLOWED_HOSTS))(method, url, headers, timeout)


@dataclass
class HttpClient:
    name: str
    rate_per_min: float = 30
    max_retries: int = 4
    base_backoff_s: float = 1.0
    max_backoff_s: float = 60.0
    timeout_s: float = 20.0
    allowed_hosts: set = field(default_factory=lambda: set(DEFAULT_ALLOWED_HOSTS))
    transport: object = None
    sleep: object = time.sleep
    user_agent: str = "keyjigi-watch/0.2 (+local)"

    def __post_init__(self):
        self.limiter = RateLimiter(self.rate_per_min, sleep=self.sleep)
        if self.transport is None:
            from ..security.egress import safe_transport
            self.transport = safe_transport(set(self.allowed_hosts))
        self.log: list[dict] = []

    def _backoff(self, attempt: int, resp: Response | None) -> float:
        if resp is not None:
            ra = resp.header("Retry-After")
            if ra.isdigit():
                return min(float(ra), self.max_backoff_s)
            reset = resp.header("X-RateLimit-Reset")
            if resp.header("X-RateLimit-Remaining") == "0" and reset.isdigit():
                return max(0.0, min(float(reset) - time.time(), self.max_backoff_s))
        # 지터(암호 용도 아님)
        return min(self.max_backoff_s, self.base_backoff_s * (2 ** attempt)) * (0.5 + random.random() / 2)  # nosec B311

    def get(self, url: str, headers: dict | None = None, etag: str | None = None,
            last_modified: str | None = None) -> Response:
        from ..security.egress import EgressBlocked, check_url
        try:
            check_url(url, self.allowed_hosts)
        except EgressBlocked as e:
            raise HostNotAllowed(str(e)) from None
        h = {"User-Agent": self.user_agent, **(headers or {})}
        if etag:
            h["If-None-Match"] = etag
        if last_modified:
            h["If-Modified-Since"] = last_modified
        resp: Response | None = None
        for attempt in range(self.max_retries + 1):
            self.limiter.acquire()
            try:
                resp = self.transport("GET", url, h, self.timeout_s)
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                self.log.append({"url": url, "attempt": attempt + 1, "error": type(e).__name__})
                if attempt == self.max_retries:
                    raise
                self.sleep(self._backoff(attempt, None))
                continue
            self.log.append({"url": url, "attempt": attempt + 1, "status": resp.status})
            if resp.status == 429 or resp.status >= 500 or (
                    resp.status == 403 and resp.header("X-RateLimit-Remaining") == "0"):
                if attempt == self.max_retries:
                    break
                self.sleep(self._backoff(attempt, resp))
                continue
            resp.attempts = attempt + 1
            return resp
        if resp is None:
            raise HttpError(0, "응답 없음")
        resp.attempts = self.max_retries + 1
        return resp
