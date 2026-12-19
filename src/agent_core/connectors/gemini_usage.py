"""Google AI(Gemini) 사용량 커넥터: Cloud Monitoring API 의 generativelanguage 지표(읽기 전용).

- 서비스 계정 키(JSON 파일 경로 GOOGLE_APPLICATION_CREDENTIALS 또는 KEYJIGI_GCP_SA_KEY)와 프로젝트 ID 가 있을 때만 켠다.
- 지표: serviceruntime.googleapis.com/api/request_count 중 resource.type=consumed_api,
  service=generativelanguage.googleapis.com. 1시간 단위(ALIGN_DELTA, 3600s)로 credential_id(API 키)와 method 별로 묶는다.
  credential_id 는 live.yaml 의 key_map 으로 내 키 이름(gemini-prod 등)에 잇는다.
- 토큰 지표(token_metrics)를 설정하면 입력과 출력 토큰 x 단가표로, 없으면 요청 수 x 요청당 단가(krw_per_request)로 1시간 비용을 셈한다.
  어느 방식인지 payload.cost_basis 에 남긴다.
- 인증: 서비스 계정 JWT 를 openssl 로 서명해 OAuth 접근 토큰으로 바꾼다(추가 의존성 없음). 토큰은 메모리에만 둔다.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess  # nosec B404  # openssl 서명만 부른다
import shutil
import tempfile
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from ..live.connectors.base import Connector, ConnectorUnavailable, PollResult, RawItem
from ..security.egress import build_opener, check_url
from ..security.envaudit import child_env

KST = timezone(timedelta(hours=9))
MONITORING = "https://monitoring.googleapis.com/v3/projects/{project}/timeSeries"
REQUEST_METRIC = "serviceruntime.googleapis.com/api/request_count"
SERVICE = "generativelanguage.googleapis.com"
SCOPE = "https://www.googleapis.com/auth/monitoring.read"
TOKEN_HOSTS = {"oauth2.googleapis.com"}


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def sa_key_path() -> Path | None:
    p = os.getenv("KEYJIGI_GCP_SA_KEY") or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
    return Path(p).expanduser() if p and Path(p).expanduser().is_file() else None


def service_account_token(key_path: Path, now: float | None = None) -> str:
    """서비스 계정 JWT(RS256)를 openssl 로 서명하고 oauth2 토큰으로 바꾼다."""
    sa = json.loads(key_path.read_text(encoding="utf-8"))
    iat = int(now or time.time())
    head = _b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    claim = _b64(json.dumps({"iss": sa["client_email"], "scope": SCOPE, "aud": sa["token_uri"],
                             "iat": iat, "exp": iat + 3600}).encode())
    signing = f"{head}.{claim}".encode()
    with tempfile.NamedTemporaryFile("w", delete=False, suffix=".pem") as f:
        os.chmod(f.name, 0o600)
        f.write(sa["private_key"])
        pem = f.name
    try:
        openssl = shutil.which("openssl") or "/usr/bin/openssl"
        cp = subprocess.run([openssl, "dgst", "-sha256", "-sign", pem], input=signing, capture_output=True,  # nosec B603  # nosemgrep: python.lang.security.audit.dangerous-subprocess-use-audit.dangerous-subprocess-use-audit
                            timeout=10, check=True, env=child_env())
    finally:
        os.unlink(pem)
    jwt = f"{head}.{claim}.{_b64(cp.stdout)}"
    body = urllib.parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": jwt}).encode()
    # 서비스 계정 파일의 token_uri 도 아웃바운드 허용 목록(https, 443, 공인 IP 고정, 리다이렉트 재검사)을 지난다
    check_url(sa["token_uri"], TOKEN_HOSTS)
    req = urllib.request.Request(sa["token_uri"], data=body, method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    with build_opener(TOKEN_HOSTS).open(req, timeout=20) as r:  # nosec B310
        return json.loads(r.read(1_000_000))["access_token"]


class GeminiUsage(Connector):
    name = "gemini_usage"
    interval_s = 3600

    def __init__(self, cfg: dict | None = None, http=None, token: Callable[[], str] | None = None):
        super().__init__(cfg)
        self.project = self.cfg.get("project_id") or os.getenv("KEYJIGI_GCP_PROJECT", "")
        self.key_map = self.cfg.get("key_map") or {}
        self.krw_per_request = float(self.cfg.get("krw_per_request", 3.0))
        self.token_metrics = self.cfg.get("token_metrics") or {}
        self.prices = self.cfg.get("prices") or {}          # 모델(method 끝)별 {input, output} 달러 / 100만 토큰
        self.krw = float(self.cfg.get("krw_per_usd", os.getenv("KRW_PER_USD", 1400)))
        if http is None:
            from ..live.http import HttpClient
            http = HttpClient(self.name, rate_per_min=float(self.cfg.get("rate_per_min", 10)),
                              allowed_hosts={"monitoring.googleapis.com"})
        self.http = http
        self._token = token

    def enabled(self) -> tuple[bool, str]:
        ok, why = super().enabled()
        if not ok:
            return ok, why
        if self._token is None and not sa_key_path():
            return False, "서비스 계정 키 없음(GOOGLE_APPLICATION_CREDENTIALS 또는 KEYJIGI_GCP_SA_KEY)"
        if not self.project:
            return False, "프로젝트 ID 없음(live.yaml project_id 또는 KEYJIGI_GCP_PROJECT)"
        return True, ""

    def token(self) -> str:
        if self._token is not None:
            return self._token()
        p = sa_key_path()
        if not p:
            raise ConnectorUnavailable("disabled", "서비스 계정 키 없음")
        return service_account_token(p)

    def _series(self, metric: str, start: datetime, end: datetime, extra: str = "") -> list[dict]:
        flt = f'metric.type="{metric}" AND resource.type="consumed_api" AND resource.labels.service="{SERVICE}"' + extra
        q = {"filter": flt, "interval.startTime": start.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
             "interval.endTime": end.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
             "aggregation.alignmentPeriod": "3600s", "aggregation.perSeriesAligner": "ALIGN_DELTA"}
        url = MONITORING.format(project=self.project) + "?" + urllib.parse.urlencode(q)
        out, page = [], ""
        for _ in range(20):
            r = self.http.get(url + (f"&pageToken={page}" if page else ""), headers={"Authorization": f"Bearer {self.token()}"})
            if r.status in (401, 403):
                raise ConnectorUnavailable("forbidden", f"모니터링 읽기 권한 없음({r.status})", r.status)
            if r.status != 200:
                raise ConnectorUnavailable("error", f"모니터링 응답 {r.status}", r.status)
            d = r.json()
            out += d.get("timeSeries") or []
            page = d.get("nextPageToken") or ""
            if not page:
                break
        return out

    @staticmethod
    def _points(ts: dict) -> list[tuple[datetime, datetime, float]]:
        out = []
        for pt in ts.get("points") or []:
            iv, v = pt["interval"], pt["value"]
            val = float(v.get("int64Value") or v.get("doubleValue") or 0)
            s = datetime.fromisoformat(iv.get("startTime", iv["endTime"]).replace("Z", "+00:00")).astimezone(KST)
            e = datetime.fromisoformat(iv["endTime"].replace("Z", "+00:00")).astimezone(KST)
            out.append((s, e, val))
        return out

    def parse(self, req_series: list[dict], tok_series: dict[str, list[dict]] | None = None) -> list[RawItem]:
        """시계열을 (키, 시간) 별 usage_snapshot 원문으로 바꾼다."""
        groups: dict[tuple[str, datetime], dict] = {}
        for ts in req_series:
            lab = ts.get("resource", {}).get("labels", {})
            cred = lab.get("credential_id", "") or ts.get("metric", {}).get("labels", {}).get("credential_id", "")
            model = (lab.get("method", "") or "").rsplit(".", 1)[-1] or "gemini"
            for s, e, val in self._points(ts):
                start = s.replace(minute=0, second=0, microsecond=0)
                g = groups.setdefault((cred, start), {"end": start + timedelta(hours=1), "requests": 0, "models": {}, "tokens": {}})
                g["requests"] += int(val)
                g["models"][model] = g["models"].get(model, 0) + int(val)
        for kind, series in (tok_series or {}).items():  # kind: input 또는 output
            for ts in series:
                lab = ts.get("resource", {}).get("labels", {})
                cred = lab.get("credential_id", "")
                for s, e, val in self._points(ts):
                    start = s.replace(minute=0, second=0, microsecond=0)
                    if (cred, start) in groups:
                        groups[(cred, start)]["tokens"][kind] = groups[(cred, start)]["tokens"].get(kind, 0) + int(val)
        items, day_sum, month_sum = [], {}, {}
        for (cred, start), g in sorted(groups.items(), key=lambda x: x[0][1]):
            tok = g["tokens"]
            if tok and self.prices:
                p = next(iter(self.prices.values()))
                usd = tok.get("input", 0) / 1e6 * p["input"] + tok.get("output", 0) / 1e6 * p["output"]
                krw, basis = int(round(usd * self.krw)), "tokens_x_price_table"
            else:
                krw, basis = int(round(g["requests"] * self.krw_per_request)), "requests_x_krw_per_request"
            key = self.key_map.get(cred, cred)
            dk, mk = (key, start.date()), (key, start.strftime("%Y-%m"))
            day_sum[dk] = day_sum.get(dk, 0) + krw
            month_sum[mk] = month_sum.get(mk, 0) + krw
            share = {m: int(round(krw * n / max(1, g["requests"]))) for m, n in g["models"].items()}
            payload = {"provider": "google", "key_id": key, "key_last4": str(cred)[-4:],
                       "window_start": start.isoformat(), "window_end": g["end"].isoformat(), "hour_cost_krw": krw,
                       "requests": g["requests"], "models": share, "day_to_date_krw": day_sum[dk],
                       "month_to_date_krw": month_sum[mk], "server_requests": g["requests"], "cost_basis": basis,
                       "origin": self.name}
            items.append(RawItem(item_key=f"usage:{key}:{start.strftime('%Y-%m-%dT%H')}", revision=1,
                                 at=g["end"].isoformat(), source="usage_snapshot", payload=payload,
                                 raw=json.dumps(payload, sort_keys=True), masked_body=json.dumps(payload, ensure_ascii=False)))
        return items

    def poll(self, cursor: dict) -> PollResult:
        now = datetime.now(KST).replace(minute=0, second=0, microsecond=0)
        since = datetime.fromisoformat(cursor["last_end"]) if cursor.get("last_end") else now - timedelta(hours=24)
        if since >= now:
            return PollResult(items=[], cursor=cursor, http_status=200, note="새 1시간 구간 없음")
        req = self._series(REQUEST_METRIC, since, now)
        tok = {k: self._series(m, since, now) for k, m in self.token_metrics.items()}
        items = self.parse(req, tok)
        last = max((datetime.fromisoformat(i.payload["window_end"]) for i in items), default=now)
        return PollResult(items=items, cursor={"last_end": max(last, since).isoformat()}, http_status=200,
                          note=f"구간 {len(items)}개")
