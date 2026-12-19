"""Google AI(Gemini) 사용량 커넥터: 녹화 응답 픽스처로 시험한다(네트워크 없음)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent_core.connectors.gemini_usage import GeminiUsage, REQUEST_METRIC, SERVICE
from agent_core.live.connectors.base import ConnectorUnavailable

FIX = Path(__file__).parent / "fixtures" / "gcp_monitoring_generativelanguage.json"


class Resp:
    def __init__(self, status: int, body: dict):
        self.status, self._b = status, body

    def json(self):
        return self._b


class FakeHttp:
    def __init__(self, status: int = 200, body: dict | None = None):
        self.status, self.body, self.calls = status, body if body is not None else json.loads(FIX.read_text()), []

    def get(self, url, headers=None, **kw):
        self.calls.append({"url": url, "headers": headers or {}})
        return Resp(self.status, self.body)


CFG = {"project_id": "keyjigi-demo", "krw_per_request": 3.4,
       "key_map": {"apikey:3f9c0a1e-ZfcW": "gemini-prod", "apikey:77d1b2c4-7GhN": "gemini-hack-dev"}}


def test_disabled_without_service_account(monkeypatch):
    monkeypatch.delenv("GOOGLE_APPLICATION_CREDENTIALS", raising=False)
    monkeypatch.delenv("KEYJIGI_GCP_SA_KEY", raising=False)
    ok, why = GeminiUsage(CFG, http=FakeHttp()).enabled()
    assert not ok and "서비스 계정" in why


def test_enabled_with_service_account_file(monkeypatch, tmp_path):
    p = tmp_path / "sa.json"
    p.write_text("{}")
    monkeypatch.setenv("KEYJIGI_GCP_SA_KEY", str(p))
    assert GeminiUsage(CFG, http=FakeHttp()).enabled() == (True, "")
    assert GeminiUsage({}, http=FakeHttp()).enabled()[0] is False  # 프로젝트 ID 없음


def test_poll_builds_usage_snapshots_from_recorded_response():
    http = FakeHttp()
    c = GeminiUsage(CFG, http=http, token=lambda: "tok-test")
    res = c.poll({"last_end": "2026-12-18T23:00:00+09:00"})
    url = http.calls[0]["url"]
    assert "monitoring.googleapis.com/v3/projects/keyjigi-demo/timeSeries" in url
    assert REQUEST_METRIC in json.dumps(url) or "request_count" in url and SERVICE.split(".")[0] in url
    assert http.calls[0]["headers"]["Authorization"] == "Bearer tok-test"
    items = {i.item_key: i.payload for i in res.items}
    big = items["usage:gemini-prod:2026-12-19T02"]
    assert big["requests"] == 18200 and big["hour_cost_krw"] == round(18200 * 3.4)
    assert big["window_start"] == "2026-12-19T02:00:00+09:00" and big["window_end"] == "2026-12-19T03:00:00+09:00"
    assert big["provider"] == "google" and big["cost_basis"] == "requests_x_krw_per_request"
    assert big["models"] == {"GenerateContent": big["hour_cost_krw"]}
    first = items["usage:gemini-prod:2026-12-19T01"]
    assert big["day_to_date_krw"] == first["hour_cost_krw"] + big["hour_cost_krw"]
    assert items["usage:gemini-hack-dev:2026-12-19T02"]["requests"] == 12
    assert res.cursor["last_end"] == "2026-12-19T03:00:00+09:00"


def test_poll_feeds_rule_engine_shape():
    """만든 원문이 판단 엔진의 사용량 사건과 같은 필드를 갖는다."""
    c = GeminiUsage(CFG, http=FakeHttp(), token=lambda: "t")
    p = c.poll({"last_end": "2026-12-18T23:00:00+09:00"}).items[0].payload
    for f in ("key_id", "window_start", "window_end", "hour_cost_krw", "requests", "models", "day_to_date_krw",
              "month_to_date_krw", "server_requests"):
        assert f in p


def test_forbidden_is_unavailable():
    c = GeminiUsage(CFG, http=FakeHttp(status=403, body={"error": {"code": 403}}), token=lambda: "t")
    with pytest.raises(ConnectorUnavailable):
        c.poll({"last_end": "2026-12-18T23:00:00+09:00"})


def test_token_metrics_use_price_table():
    body = json.loads(FIX.read_text())
    tok = {"timeSeries": [{"resource": {"labels": {"credential_id": "apikey:3f9c0a1e-ZfcW"}},
                           "points": [{"interval": {"startTime": "2026-12-18T17:00:00Z", "endTime": "2026-12-18T18:00:00Z"},
                                       "value": {"int64Value": "1000000"}}]}]}
    c = GeminiUsage({**CFG, "prices": {"gemini": {"input": 2.0, "output": 12.0}}, "krw_per_usd": 1400}, http=FakeHttp(),
                    token=lambda: "t")
    items = c.parse(body["timeSeries"], {"input": tok["timeSeries"]})
    big = next(i.payload for i in items if i.item_key == "usage:gemini-prod:2026-12-19T02")
    assert big["cost_basis"] == "tokens_x_price_table" and big["hour_cost_krw"] == 2800
