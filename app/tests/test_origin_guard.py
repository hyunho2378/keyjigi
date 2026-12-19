"""app/server.py 출처 검사 시험. 서버를 빈 포트에 띄우고 다른 출처의 쓰기 요청이 403 인지 본다.

실행: uv run --no-sync python app/tests/test_origin_guard.py  (pytest 로도 돈다)
"""
from __future__ import annotations

import http.client
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


PORT = int(os.getenv("GUARD_PORT") or _free_port())
O = f"http://127.0.0.1:{PORT}"


def req(method, path, body=None, headers=None, host=None):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
    h = {"Host": host or f"127.0.0.1:{PORT}", **(headers or {})}
    c.request(method, path, body=body, headers=h)
    r = c.getresponse()
    data = r.read()
    out = (r.status, r.getheader("Set-Cookie") or "", data)
    c.close()
    return out


def cookie_token() -> str:
    st, sc, _ = req("GET", "/")
    assert st == 200 and "SameSite=Strict" in sc, (st, sc)
    return sc.split(";")[0].split("=", 1)[1]


CASES = []


def case(fn):
    CASES.append(fn)
    return fn


@case
def test_cross_origin_text_plain_post_403():
    st, _, _ = req("POST", "/api/live/sources/api_usage/poll", body="{}",
                   headers={"Origin": "https://evil.example", "Content-Type": "text/plain"})
    assert st == 403, st


@case
def test_cross_origin_json_post_with_token_403():
    t = cookie_token()
    st, _, _ = req("POST", "/api/session", body="{}", headers={
        "Origin": "https://evil.example", "Content-Type": "application/json",
        "Cookie": f"kj_csrf={t}", "X-Keyjigi-CSRF": t})
    assert st == 403, st


@case
def test_sec_fetch_cross_site_403():
    t = cookie_token()
    st, _, _ = req("POST", "/api/session", body="{}", headers={
        "Origin": O, "Sec-Fetch-Site": "cross-site", "Content-Type": "application/json",
        "Cookie": f"kj_csrf={t}", "X-Keyjigi-CSRF": t})
    assert st == 403, st


@case
def test_same_origin_text_plain_403():
    t = cookie_token()
    st, _, _ = req("POST", "/api/session", body="{}", headers={
        "Origin": O, "Content-Type": "text/plain", "Cookie": f"kj_csrf={t}", "X-Keyjigi-CSRF": t})
    assert st == 403, st


@case
def test_missing_or_wrong_token_403():
    t = cookie_token()
    base = {"Origin": O, "Content-Type": "application/json"}
    for extra in ({}, {"Cookie": f"kj_csrf={t}"}, {"X-Keyjigi-CSRF": t},
                  {"Cookie": f"kj_csrf={t}", "X-Keyjigi-CSRF": t + "x"},
                  {"Cookie": "kj_csrf=forged", "X-Keyjigi-CSRF": "forged"}):
        st, _, _ = req("POST", "/api/session", body="{}", headers={**base, **extra})
        assert st == 403, (extra, st)


@case
def test_missing_origin_post_403():
    t = cookie_token()
    st, _, _ = req("POST", "/api/session", body="{}", headers={
        "Content-Type": "application/json", "Cookie": f"kj_csrf={t}", "X-Keyjigi-CSRF": t})
    assert st == 403, st


@case
def test_foreign_host_403():
    for host in ("evil.example", f"evil.example:{PORT}", "127.0.0.1:1", "0.0.0.0"):
        st, _, _ = req("GET", "/api/meta", host=host)
        assert st == 403, (host, st)


@case
def test_cross_origin_get_403():
    st, _, _ = req("GET", "/api/live/events?limit=1", headers={"Origin": "https://evil.example"})
    assert st == 403, st


@case
def test_same_origin_ok():
    st, _, _ = req("GET", "/api/meta", host=f"localhost:{PORT}")
    assert st == 200, st
    t = cookie_token()
    st, _, data = req("POST", "/api/session", body=json.dumps({}), headers={
        "Origin": O, "Content-Type": "application/json; charset=utf-8",
        "Cookie": f"other=1; kj_csrf={t}", "X-Keyjigi-CSRF": t})
    assert st == 200, (st, data[:200])


_proc = None


def setup_module(_=None):
    global _proc
    env = {**os.environ, "APP_PORT": str(PORT)}
    _proc = subprocess.Popen([sys.executable, "app/server.py"], cwd=ROOT, env=env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", PORT), timeout=0.2).close()
            return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError("서버가 뜨지 않았다")


def teardown_module(_=None):
    if _proc:
        _proc.terminate()
        _proc.wait(10)


if __name__ == "__main__":
    setup_module()
    fails = 0
    try:
        for fn in CASES:
            try:
                fn()
                print("통과", fn.__name__)
            except AssertionError as e:
                fails += 1
                print("실패", fn.__name__, e)
    finally:
        teardown_module()
    print(f"{len(CASES) - fails}/{len(CASES)} 통과")
    sys.exit(1 if fails else 0)
