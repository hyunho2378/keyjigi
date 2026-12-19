"""보안 시험 공통: 가짜 키, 키 검증 전송기, 보안 서비스 픽스처."""
from __future__ import annotations

import os
import secrets
import string

import pytest

os.environ["KEYJIGI_VAULT"] = "file"  # 시험은 사용자 키체인을 건드리지 않는다

from conftest import FakeTransport, live_cfg  # noqa: E402

ANTH_MODELS = "https://api.anthropic.com/v1/models"
OPENAI_MODELS = "https://api.openai.com/v1/models"
GOOGLE_MODELS = "https://generativelanguage.googleapis.com/v1beta/models"


def fake_key(provider: str = "anthropic") -> str:
    """시험마다 새로 뽑는 형식만 맞는 가짜 키(어느 제공사에서도 통하지 않는다)."""
    alnum = string.ascii_letters + string.digits
    body = "".join(secrets.choice(alnum) for _ in range(93))
    if provider == "anthropic":
        return f"sk-ant-api03-{body}AA"
    if provider == "openai":
        return "sk-proj-" + body[:48] + "T3BlbkFJ" + body[48:80]
    return "AIza" + body[:35]


def write_env(path, var: str, value: str):
    path.write_text(f"{var}={value}\n")
    os.chmod(path, 0o600)
    return path


def transport(*responses, prefix=ANTH_MODELS):
    return FakeTransport({prefix: list(responses)})


@pytest.fixture
def sec_service(tmp_path):
    """키 검증 전송기를 갈아 끼울 수 있는 실시간 서비스."""
    from agent_core.live.api import build_service
    holder = {"t": FakeTransport({ANTH_MODELS: [(200, {}, {"data": [{"id": "claude"}]})]})}

    def tr(method, url, headers, timeout):
        return holder["t"](method, url, headers, timeout)
    svc = build_service(live_cfg(tmp_path / "live"), testing=True, connectors=[], key_transport=tr)
    svc.transport_holder = holder
    yield svc
    svc.runner.close()
    svc.store.close()
    svc.secdb.close()


@pytest.fixture
def sec_client(sec_service):
    from fastapi.testclient import TestClient
    from agent_core.live.api import create_app
    c = TestClient(create_app(sec_service))
    c.headers.update({"Authorization": f"Bearer {sec_service.token}"})
    return c


def register(svc, label: str, provider: str, value: str, tmp_path):
    from agent_core.security.vault import read_env_file_value
    var = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "google": "GEMINI_API_KEY"}[provider]
    tmp_path.mkdir(parents=True, exist_ok=True)
    p = write_env(tmp_path / f"{label}.env", var, value)
    return svc.vault.add(label, provider, read_env_file_value(p, var), owner_confirmed=True)
