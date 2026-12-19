"""공통 픽스처: 오프라인 재생 기록(A, B), 실시간 감시 서비스(임시 상태 폴더), 녹화 응답 전송기."""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures"
sys.path.insert(0, str(ROOT / "src"))
os.environ["DOMAIN"] = "apikey_guard"
os.environ.setdefault("LANGSMITH_TRACING", "false")
os.environ.pop("KEYJIGI_MODEL", None)

from agent_core.live.http import Response  # noqa: E402


def fixture_json(name: str):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def defang(x):
    """픽스처의 ~FAKE~ 표시를 지워 실제 형식으로 되돌린다(저장소에는 형식을 깬 값만 둔다)."""
    if isinstance(x, str):
        return x.replace("~FAKE~", "")
    if isinstance(x, list):
        return [defang(v) for v in x]
    if isinstance(x, dict):
        return {k: defang(v) for k, v in x.items()}
    return x


class FakeTransport:
    """URL 앞부분으로 녹화 응답을 고르는 전송기. 호출 기록을 남긴다."""

    def __init__(self, routes: dict):
        self.routes = routes  # {url_prefix: [Response 또는 (status, headers, body)] 차례로}
        self.calls: list[dict] = []

    def __call__(self, method, url, headers, timeout):
        self.calls.append({"method": method, "url": url, "headers": dict(headers)})
        for prefix, seq in self.routes.items():
            if url.startswith(prefix):
                r = seq.pop(0) if len(seq) > 1 else seq[0]
                if isinstance(r, Exception):
                    raise r
                st, hd, body = r
                b = body if isinstance(body, bytes) else (body.encode() if isinstance(body, str) else json.dumps(body).encode())
                return Response(st, hd, b, url)
        return Response(404, {}, b"{}", url)


@pytest.fixture(scope="session")
def replay_records(tmp_path_factory):
    """오프라인 재생 A, B 기록(make demo-offline 과 같은 경로)."""
    from agent_core.pipeline import Replayer
    out = tmp_path_factory.mktemp("out")
    recs = {}
    for pid in ("A", "B"):
        rp = Replayer(profile_id=pid, mode="offline", events_dir=ROOT / "domain" / "apikey_guard" / "events", out_root=out)
        recs[pid] = rp.run()
    return {"out": out, "records": recs}


def live_cfg(tmp: Path, **over) -> dict:
    from agent_core.live.runtime import load_config
    cfg = load_config(ROOT / "domain" / "apikey_guard" / "live.yaml")
    cfg["state_dir"] = tmp
    cfg["model"] = "offline"
    for k in cfg["connectors"]:
        cfg["connectors"][k] = {"enabled": False}
    cfg.update(over)
    return cfg


@pytest.fixture
def live_service(tmp_path):
    from agent_core.live.api import build_service
    svc = build_service(live_cfg(tmp_path / "live"), testing=True, connectors=[])
    yield svc
    svc.runner.close()
    svc.store.close()


@pytest.fixture
def api_client(live_service):
    from fastapi.testclient import TestClient
    from agent_core.live.api import create_app
    c = TestClient(create_app(live_service))
    c.headers.update({"Authorization": f"Bearer {live_service.token}"})
    return c


def abuse_payload(cost: int = 40000) -> dict:
    return {"provider": "google", "key_id": "gemini-prod", "key_last4": "ZfcW",
            "window_start": "2026-12-19T01:00:00+09:00", "window_end": "2026-12-19T02:00:00+09:00",
            "hour_cost_krw": cost, "requests": 12400, "models": {"gemini-3-pro-image": cost},
            "day_to_date_krw": cost + 1200, "month_to_date_krw": cost + 12000, "server_requests": 35}


def copy_repo_tree(src: Path, dst: Path) -> Path:
    shutil.copytree(src, dst)
    return dst
