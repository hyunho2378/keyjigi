"""화면 서버(app/server.py)의 SSE 중계가 1회용 표를 쓰고, 감시 API 의 요청 거부 규칙(Host, Origin, JSON 쓰기)을 지나는지 본다."""
from __future__ import annotations

import http.client
import importlib.util
import socket
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import pytest

from sechelp import sec_service  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def live_api(sec_service):  # noqa: F811
    import uvicorn
    from agent_core.live.api import create_app
    port = _free_port()
    srv = uvicorn.Server(uvicorn.Config(create_app(sec_service), host="127.0.0.1", port=port, log_level="error"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    yield sec_service, port
    srv.should_exit = True
    th.join(5)


def _app_server(port: int):
    spec = importlib.util.spec_from_file_location("keyjigi_app_server_t", ROOT / "app" / "server.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.LIVE_URL = urlparse(f"http://127.0.0.1:{port}")
    return mod


def test_app_stream_ticket_passes_api_guard_and_is_single_use(live_api):
    svc, port = live_api
    mod = _app_server(port)
    t = mod.stream_ticket(f"Bearer {svc.token}")
    assert t and svc.token not in t

    def get(ticket):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request("GET", f"/v1/stream?once=1&ticket={ticket}", headers={"Accept": "text/event-stream"})
        r = c.getresponse()
        r.read()
        c.close()
        return r.status
    assert get(t) == 200   # Authorization 없이 표만으로 열린다
    assert get(t) == 401   # 같은 표는 다시 쓰지 못한다


def test_app_stream_ticket_rejects_wrong_token(live_api):
    _, port = live_api
    mod = _app_server(port)
    with pytest.raises(PermissionError):
        mod.stream_ticket("Bearer wrong-token")


def test_app_stream_source_has_no_query_token():
    src = (ROOT / "app" / "server.py").read_text(encoding="utf-8")
    body = src[src.index("def live_stream"):src.index("def do_GET")]
    assert "ticket=" not in body or "urlencode" in body
    assert '"token"' in body and 'headers["Authorization"]' in body  # 손님 주소의 token 은 버리고, 긴 토큰은 표 발급에만 쓴다
