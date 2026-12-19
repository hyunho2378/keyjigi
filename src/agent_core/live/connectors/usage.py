"""제공사 사용량 커넥터: OpenAI Usage/Costs API, Anthropic Admin usage/cost API(읽기 전용).

관리자 키가 환경변수(OPENAI_ADMIN_KEY, ANTHROPIC_ADMIN_KEY)에 있을 때만 켠다. 없으면 비활성으로 표시한다.
끝난 1시간 버킷마다 usage_snapshot 원문 1개를 만든다. 시간 비용은 토큰 수와 단가표(live.yaml prices)로 셈하고,
오늘과 이번 달 누적은 Costs API 의 실제 청구액을 쓴다. 커서는 마지막으로 처리한 버킷 끝 시각이다.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from ..http import HttpClient
from .base import Connector, ConnectorUnavailable, PollResult, RawItem

KST = timezone(timedelta(hours=9))
DEFAULT_PRICES = {"default": {"input": 2.5, "output": 10.0}}  # USD / 1M 토큰. live.yaml 의 prices 로 덮어쓴다


def _ts(t: int | float | str) -> datetime:
    if isinstance(t, (int, float)):
        return datetime.fromtimestamp(t, tz=timezone.utc).astimezone(KST)
    return datetime.fromisoformat(str(t).replace("Z", "+00:00")).astimezone(KST)


def price_krw(model: str, inp: int, out: int, prices: dict, krw_per_usd: float) -> int:
    p = next((v for k, v in prices.items() if k != "default" and model.startswith(k)), prices.get("default"))
    usd = inp / 1e6 * p["input"] + out / 1e6 * p["output"]
    return int(round(usd * krw_per_usd))


class _UsageBase(Connector):
    provider = ""
    env = ""
    interval_s = 3600

    def __init__(self, cfg: dict | None = None, http: HttpClient | None = None):
        super().__init__(cfg)
        self.env = self.cfg.get("env", self.env)
        self.http = http or HttpClient(self.name, rate_per_min=float(self.cfg.get("rate_per_min", 10)))
        self.prices = {**DEFAULT_PRICES, **(self.cfg.get("prices") or {})}
        self.krw = float(self.cfg.get("krw_per_usd", os.getenv("KRW_PER_USD", 1400)))
        self.key_map = self.cfg.get("key_map") or {}

    def key(self) -> str | None:
        return os.getenv(self.env) or None

    def enabled(self) -> tuple[bool, str]:
        ok, why = super().enabled()
        if not ok:
            return ok, why
        if not self.key():
            return False, f"관리자 키 없음({self.env} 환경변수가 비어 있음)"
        return True, ""

    def _check(self, r):
        if r.status in (401, 403):
            raise ConnectorUnavailable("forbidden", f"관리자 키 권한 없음({r.status})", r.status)
        if r.status != 200:
            raise RuntimeError(f"HTTP {r.status}")

    def snapshots(self, hourly: list[dict], day_cost: dict, month_cost: dict, since: datetime | None) -> list[RawItem]:
        """hourly = [{start, end, key_id, model, input, output, requests}] → 키와 시간 구간별 usage_snapshot."""
        groups: dict[tuple, dict] = {}
        for h in hourly:
            if since and h["end"] <= since:
                continue
            g = groups.setdefault((h["key_id"], h["start"]), {"end": h["end"], "models": {}, "requests": 0, "krw": 0})
            krw = price_krw(h["model"], h["input"], h["output"], self.prices, self.krw)
            g["models"][h["model"]] = g["models"].get(h["model"], 0) + krw
            g["requests"] += h["requests"]
            g["krw"] += krw
        items = []
        for (key, start), g in sorted(groups.items(), key=lambda x: x[0][1]):
            day = start.date().isoformat()
            payload = {"provider": self.provider, "key_id": self.key_map.get(key, key), "key_last4": str(key)[-4:],
                       "window_start": start.isoformat(), "window_end": g["end"].isoformat(), "hour_cost_krw": g["krw"],
                       "requests": g["requests"], "models": g["models"],
                       "day_to_date_krw": int(day_cost.get(day, g["krw"])), "month_to_date_krw": int(month_cost.get(key, sum(day_cost.values()))),
                       "server_requests": g["requests"], "cost_basis": "tokens_x_price_table", "origin": self.name}
            items.append(RawItem(item_key=f"usage:{payload['key_id']}:{start.strftime('%Y-%m-%dT%H')}", revision=1,
                                 at=g["end"].isoformat(), source="usage_snapshot", payload=payload,
                                 raw=json.dumps(payload, sort_keys=True), masked_body=json.dumps(payload, ensure_ascii=False)))
        return items


class OpenAIUsage(_UsageBase):
    name = "openai_usage"
    provider = "openai"
    env = "OPENAI_ADMIN_KEY"
    BASE = "https://api.openai.com/v1/organization"

    def _get_all(self, path: str, params: dict) -> list[dict]:
        out, page = [], None
        h = {"Authorization": f"Bearer {self.key()}", "Content-Type": "application/json"}
        for _ in range(20):
            q = {**params, **({"page": page} if page else {})}
            r = self.http.get(f"{self.BASE}/{path}?{urlencode(q, doseq=True)}", headers=h)
            self._check(r)
            d = r.json()
            out += d.get("data") or []
            if not d.get("has_more"):
                break
            page = d.get("next_page")
        return out

    @staticmethod
    def parse_completions(buckets: list[dict]) -> list[dict]:
        rows = []
        for b in buckets:
            for x in b.get("results") or []:
                rows.append({"start": _ts(b["start_time"]), "end": _ts(b["end_time"]), "key_id": x.get("project_id") or "org",
                             "model": x.get("model") or "unknown", "input": int(x.get("input_tokens") or 0),
                             "output": int(x.get("output_tokens") or 0), "requests": int(x.get("num_model_requests") or 0)})
        return rows

    def parse_costs(self, buckets: list[dict]) -> tuple[dict, dict]:
        day, month = {}, {}
        for b in buckets:
            d = _ts(b["start_time"]).date().isoformat()
            for x in b.get("results") or []:
                krw = float((x.get("amount") or {}).get("value") or 0) * self.krw
                day[d] = day.get(d, 0) + krw
                k = x.get("project_id") or "org"
                month[k] = month.get(k, 0) + krw
        return day, month

    def poll(self, cursor: dict) -> PollResult:
        now = datetime.now(KST).replace(minute=0, second=0, microsecond=0)
        since = _ts(cursor["last_end"]) if cursor.get("last_end") else now - timedelta(hours=24)
        start = int(since.timestamp())
        hourly = self.parse_completions(self._get_all("usage/completions", {
            "start_time": start, "bucket_width": "1h", "group_by": ["project_id", "model"], "limit": 24}))
        month0 = now.replace(day=1, hour=0)
        day, month = self.parse_costs(self._get_all("costs", {"start_time": int(month0.timestamp()), "bucket_width": "1d",
                                                                 "group_by": ["project_id"], "limit": 31}))
        hourly = [h for h in hourly if h["end"] <= now]
        items = self.snapshots(hourly, day, month, since)
        last = max((h["end"] for h in hourly), default=since)
        return PollResult(items=items, cursor={"last_end": last.isoformat()}, http_status=200,
                          note=f"시간 버킷 {len(hourly)}개, 스냅샷 {len(items)}개")


class AnthropicUsage(_UsageBase):
    name = "anthropic_usage"
    provider = "anthropic"
    env = "ANTHROPIC_ADMIN_KEY"
    BASE = "https://api.anthropic.com/v1/organizations"

    def _get_all(self, path: str, params: dict) -> list[dict]:
        out, page = [], None
        h = {"x-api-key": self.key() or "", "anthropic-version": "2023-06-01"}
        for _ in range(20):
            q = {**params, **({"page": page} if page else {})}
            r = self.http.get(f"{self.BASE}/{path}?{urlencode(q, doseq=True)}", headers=h)
            self._check(r)
            d = r.json()
            out += d.get("data") or []
            if not d.get("has_more"):
                break
            page = d.get("next_page")
        return out

    @staticmethod
    def parse_messages(buckets: list[dict]) -> list[dict]:
        rows = []
        for b in buckets:
            for x in b.get("results") or []:
                cc = x.get("cache_creation") or {}
                inp = int(x.get("uncached_input_tokens") or 0) + int(x.get("cache_read_input_tokens") or 0) + sum(
                    int(v or 0) for v in cc.values())
                rows.append({"start": _ts(b["starting_at"]), "end": _ts(b["ending_at"]), "key_id": x.get("api_key_id") or "org",
                             "model": x.get("model") or "unknown", "input": inp, "output": int(x.get("output_tokens") or 0),
                             "requests": 0})  # 이 보고서에는 요청 수가 없다
        return rows

    def parse_costs(self, buckets: list[dict]) -> tuple[dict, dict]:
        day, month = {}, {}
        for b in buckets:
            d = _ts(b["starting_at"]).date().isoformat()
            for x in b.get("results") or []:
                krw = float(x.get("amount") or 0) / 100 * self.krw  # amount 는 센트 단위 소수 문자열
                day[d] = day.get(d, 0) + krw
                k = x.get("workspace_id") or "org"
                month[k] = month.get(k, 0) + krw
        return day, month

    def poll(self, cursor: dict) -> PollResult:
        now = datetime.now(KST).replace(minute=0, second=0, microsecond=0)
        since = _ts(cursor["last_end"]) if cursor.get("last_end") else now - timedelta(hours=24)
        iso = since.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        hourly = self.parse_messages(self._get_all("usage_report/messages", {
            "starting_at": iso, "bucket_width": "1h", "group_by[]": ["api_key_id", "model"], "limit": 24}))
        month0 = now.replace(day=1, hour=0).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        day, month = self.parse_costs(self._get_all("cost_report", {"starting_at": month0, "bucket_width": "1d", "limit": 31}))
        hourly = [h for h in hourly if h["end"] <= now]
        items = self.snapshots(hourly, day, month, since)
        last = max((h["end"] for h in hourly), default=since)
        return PollResult(items=items, cursor={"last_end": last.isoformat()}, http_status=200,
                          note=f"시간 버킷 {len(hourly)}개, 스냅샷 {len(items)}개")
