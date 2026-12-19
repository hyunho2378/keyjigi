"""키 평문 전수 검사: 상태 폴더 모든 파일과 SQLite 모든 칸, 로그, 표준 출력, API 응답, SSE, 저장소 작업 트리와 git 기록 전체."""
from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path

import pytest

from sechelp import ANTH_MODELS, fake_key, register, sec_client, sec_service  # noqa: F401
from conftest import FakeTransport, ROOT
from test_api import post_event
from test_security import dump_dir


def test_registered_key_never_leaves_vault(sec_service, sec_client, tmp_path, caplog, capsys):
    from agent_core.masking import install_log_masking
    install_log_masking()
    key = fake_key()
    register(sec_service, "anth-me", "anthropic", key, tmp_path / "in")
    (tmp_path / "in" / "anth-me.env").unlink()
    bodies = []
    with caplog.at_level(logging.DEBUG):
        bodies.append(sec_client.post("/v1/keys/anth-me/verify").text)
        sec_service.transport_holder["t"] = FakeTransport({ANTH_MODELS: [(401, {}, {"error": {"type": "authentication_error",
                                                                                               "message": f"bad key {key}"}})]})
        bodies.append(sec_client.post("/v1/keys/anth-me/verify").text)
        bodies.append(sec_client.post("/v1/keys/anth-me/revocation", json={"accepted": True}).text)
        bodies.append(sec_client.post("/v1/keys/anth-me/revocation/confirm", json={"attempts": 1}).text)
        payload = {"alert_number": 1, "repo": "grad-project", "visibility": "public", "path": "a.py", "line": 1,
                   "commit": "abc1234", "commit_message": f"oops {key}", "secret_type": "anthropic-api-key", "secret": key,
                   "validity": "active", "publicly_leaked": True, "note": f"줄 {key}"}
        bodies.append(post_event(sec_client, sec_service, {"source": "secret_scan", "item_key": "gh:a:1", "payload": payload}).text)
        for p in ("/v1/keys", "/v1/security/status", "/v1/audit", "/v1/ledger/raw", "/v1/inbox", "/v1/approvals?status=all",
                  "/v1/events", "/v1/sources"):
            bodies.append(sec_client.get(p).text)
        bodies.append(sec_client.get("/v1/stream", params={"once": 1}).text)
        logging.getLogger("x").warning("leak attempt %s", key)
    out = capsys.readouterr()
    state = sec_service.cfg["state_dir"]
    blob = dump_dir(state)
    secret_file = state / "vault" / "secrets" / "anth-me.secret"
    assert secret_file.read_text() == key and oct(secret_file.stat().st_mode & 0o777) == "0o600"
    blob_wo_vault = blob.replace(key, "", 1) if key in secret_file.read_text() else blob
    places = {"state": blob_wo_vault, "responses": "\n".join(bodies), "stdout": out.out, "stderr": out.err,
              "logs": "\n".join(r.getMessage() for r in caplog.records)}
    leaked = [k for k, v in places.items() if key in v]
    assert leaked == [], leaked
    assert blob.count(key) == 1  # 보관소 파일 1곳에만 있다


def _real_key_values() -> list[bytes]:
    vals = []
    for p in sorted(Path(os.path.expanduser("~/.config/keyjigi")).glob("*.env")):
        for line in p.read_bytes().splitlines():
            k, sep, v = line.partition(b"=")
            v = v.strip().strip(b"'\"")
            if sep and len(v) >= 20:
                vals.append(v)
    return vals


@pytest.mark.skipif(not _real_key_values(), reason="이 컴퓨터에 실제 키 파일이 없다")
def test_real_keys_absent_from_tree_and_git_history():
    """실제 키 값이 작업 트리(추적 파일과 out, var, docs)와 git 기록의 모든 객체 어디에도 없다. 값은 출력하지 않는다."""
    vals = _real_key_values()
    hits = []
    tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, check=True).stdout.split(b"\0")
    files = {ROOT / f.decode() for f in tracked if f}
    for d in ("out", "var", "docs"):
        files |= {p for p in (ROOT / d).rglob("*") if p.is_file()} if (ROOT / d).exists() else set()
    for p in files:
        try:
            data = p.read_bytes()
        except OSError:
            continue
        hits += [str(p.relative_to(ROOT)) for v in vals if v in data]
    proc = subprocess.Popen(["git", "-C", str(ROOT), "cat-file", "--batch-all-objects", "--batch"], stdout=subprocess.PIPE)
    tail = b""
    n = 0
    for chunk in iter(lambda: proc.stdout.read(1 << 20), b""):
        buf = tail + chunk
        n += len(chunk)
        if any(v in buf for v in vals):
            hits.append("git-object")
            break
        tail = buf[-256:]
    proc.wait()
    assert n > 0 and hits == [], f"평문 발견 {len(hits)}곳"
