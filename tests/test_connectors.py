"""커넥터 파서와 커서, 재시도와 백오프, 속도 제한, 호스트 허용 목록(녹화 응답 픽스처)."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from agent_core.live.connectors.base import ConnectorUnavailable
from agent_core.live.connectors.calendar_ics import CalendarICS, parse_ics
from agent_core.live.connectors.deprecations import Deprecations, find_usage, parse_date, parse_page
from agent_core.live.connectors.git_commits import GitCommits, parse_show, scan_commit
from agent_core.live.connectors.github_secret_scanning import GitHubSecretScanning
from agent_core.live.connectors.usage import AnthropicUsage, OpenAIUsage
from agent_core.live.http import HostNotAllowed, HttpClient, RateLimiter
from conftest import FIX, ROOT, FakeTransport, defang, fixture_json

GH = "https://api.github.com/repos/hyunho2378/demo"


def gh_conn(routes, repos=("hyunho2378/demo",)):
    t = FakeTransport(routes)
    http = HttpClient("gh", transport=t, sleep=lambda s: None, rate_per_min=6000)
    return GitHubSecretScanning({"repos": list(repos)}, http=http, token_fn=lambda: "test-token"), t


# ---------- GitHub ----------

def test_github_empty_recorded_response():
    f = fixture_json("github_alerts_empty.json")
    c, t = gh_conn({f"{GH}/secret-scanning/alerts": [(200, f["headers"], f["body"])]})
    assert c.enabled() == (True, "")
    res = c.poll({})
    assert res.items == [] and res.http_status == 200 and res.rate_remaining == 4998
    assert res.cursor["hyunho2378/demo"]["etag"] == f["headers"]["ETag"]
    assert t.calls[0]["headers"]["Authorization"] == "Bearer test-token"


def test_github_alerts_parse_and_cursor_and_304():
    f = defang(fixture_json("github_alerts_open.json"))
    locs = fixture_json("github_alert_locations.json")
    routes = {f"{GH}/secret-scanning/alerts/7/locations": [(200, {}, locs)],
              f"{GH}/secret-scanning/alerts/8/locations": [(200, {}, [])],
              f"{GH}/secret-scanning/alerts": [(200, f["headers"], f["body"]), (304, {}, b"")],
              GH: [(200, {}, {"visibility": "public"})]}
    c, t = gh_conn(routes)
    res = c.poll({})
    assert [i.item_key for i in res.items] == ["gh:hyunho2378/demo:alert-7", "gh:hyunho2378/demo:alert-8"]
    p = res.items[0].payload
    assert p["repo"] == "demo" and p["visibility"] == "public" and p["path"] == "src/settings_local.py" and p["line"] == 4
    assert p["commit"] == "c81e5f0" and p["validity"] == "active"
    assert "sk-ant-api03" not in res.items[0].masked_body  # 해시 장부 본문에는 비밀값이 없다
    assert res.items[0].at.endswith("+09:00")
    # 같은 커서로 다시: ETag 조건부 요청 → 304 → 새 항목 없음
    res2 = c.poll(res.cursor)
    assert res2.items == [] and "304" in res2.note
    assert t.calls[-1]["headers"].get("If-None-Match") == f["headers"]["ETag"]


def test_github_updated_alert_new_revision():
    f = defang(fixture_json("github_alerts_open.json"))
    body2 = json.loads(json.dumps(f["body"]))
    body2[0]["updated_at"] = "2026-12-19T01:00:00Z"
    body2[0]["validity"] = "inactive"
    routes = {f"{GH}/secret-scanning/alerts/": [(200, {}, [])],
              f"{GH}/secret-scanning/alerts": [(200, {}, f["body"]), (200, {}, body2)], GH: [(200, {}, {"visibility": "private"})]}
    c, _ = gh_conn(routes)
    r1 = c.poll({})
    r2 = c.poll(r1.cursor)
    assert [(i.item_key, i.revision) for i in r2.items] == [("gh:hyunho2378/demo:alert-7", 2)]


@pytest.mark.parametrize("code,status", [(404, "unavailable"), (403, "forbidden")])
def test_github_unavailable(code, status):
    c, _ = gh_conn({f"{GH}/secret-scanning/alerts": [(code, {}, {"message": "x"})]})
    with pytest.raises(ConnectorUnavailable) as e:
        c.poll({})
    assert e.value.status == status and e.value.http_status == code


def test_github_pagination():
    page2 = f"{GH}/secret-scanning/alerts?page=2"
    a = lambda n: {"number": n, "updated_at": f"2026-12-18T0{n}:00:00Z", "secret_type": "x", "validity": "unknown"}  # noqa: E731
    routes = {page2: [(200, {}, [a(2)])],
              f"{GH}/secret-scanning/alerts": [(200, {"Link": f'<{page2}>; rel="next"'}, [a(1)])],
              GH: [(200, {}, {"visibility": "public"})]}
    c, _ = gh_conn(routes)
    assert len(c.poll({}).items) == 2


def test_github_disabled_without_token_or_repos():
    assert GitHubSecretScanning({"repos": []}, token_fn=lambda: "t").enabled()[0] is False
    ok, why = GitHubSecretScanning({"repos": ["a/b"]}, token_fn=lambda: None).enabled()
    assert not ok and "토큰" in why


# ---------- HTTP: 재시도, 백오프, 속도 제한, 허용 목록 ----------

def test_http_retry_after_429_then_ok():
    slept = []
    t = FakeTransport({"https://api.github.com/x": [(429, {"Retry-After": "2"}, b""), (502, {}, b""), (200, {}, b"{}")]})
    h = HttpClient("t", transport=t, sleep=slept.append, rate_per_min=6000)
    r = h.get("https://api.github.com/x")
    assert r.status == 200 and r.attempts == 3
    assert slept[0] == 2.0 and len(t.calls) == 3


def test_http_gives_up_after_max_retries():
    t = FakeTransport({"https://api.github.com/x": [(503, {}, b"")]})
    h = HttpClient("t", transport=t, sleep=lambda s: None, max_retries=2, rate_per_min=6000)
    assert h.get("https://api.github.com/x").status == 503 and len(t.calls) == 3


def test_http_network_error_retry():
    t = FakeTransport({"https://api.github.com/x": [ConnectionError("down"), (200, {}, b"{}")]})
    h = HttpClient("t", transport=t, sleep=lambda s: None, rate_per_min=6000)
    assert h.get("https://api.github.com/x").status == 200


def test_http_host_allowlist():
    h = HttpClient("t", transport=FakeTransport({}), sleep=lambda s: None)
    with pytest.raises(HostNotAllowed):
        h.get("https://evil.example.com/steal")


def test_rate_limiter_waits():
    clock = [0.0]
    waits = []
    rl = RateLimiter(60, burst=2, clock=lambda: clock[0], sleep=lambda s: waits.append(s))
    assert rl.acquire() == 0 and rl.acquire() == 0
    assert rl.acquire() == pytest.approx(1.0)  # 1분에 60번 = 1초에 1번


# ---------- 로컬 git ----------

def _git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                        "GIT_COMMITTER_EMAIL": "t@t"})


def test_parse_show_line_numbers():
    text = ("abc\x002026-12-19T10:00:00+09:00\x00msg\n\ndiff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n"
            "@@ -1,0 +5,2 @@\n+first\n+second\n")
    info, added = parse_show(text)
    assert info["subject"] == "msg" and added == [("x.py", 5, "first"), ("x.py", 6, "second")]


def test_git_commit_scan_cursor(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "a.txt").write_text("hello\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "init")
    fake = "sk-ant-api03-" + "Zx9" * 30 + "-AA"  # 시험 중에만 만드는 값
    (repo / "settings.py").write_text(f'KEY = "{fake}"\n')
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "add key")
    c = GitCommits({"repos": [{"name": "r", "path": str(repo), "visibility": "public"}]})
    assert c.enabled()[0]
    res = c.poll({})
    assert len(res.items) == 1
    it = res.items[0]
    assert it.payload["path"] == "settings.py" and it.payload["line"] == 1 and it.payload["secret"] == fake
    assert fake not in it.masked_body and fake not in str(it.raw)
    assert it.payload["publicly_leaked"] is True
    # 커서 이후 새 커밋이 없으면 아무것도 없다
    assert c.poll(res.cursor).items == []
    (repo / "b.txt").write_text("no secret\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "clean")
    r3 = c.poll(res.cursor)
    assert r3.items == [] and r3.meta["commits_scanned"] == 1


def test_scan_commit_ignores_removed_lines():
    fake = "AIza" + "Sy" + "B" * 33
    text = f"s\x00t\x00m\n\n--- a/x\n+++ b/x\n@@ -3 +3,0 @@\n-old {fake}\n"
    assert scan_commit(text)[1] == []


# ---------- 모델 폐기 공지 ----------

@pytest.mark.parametrize("s,out", [("Jan 6, 2027", ("2027-01-06", False)), ("January 22, 2027", ("2027-01-22", False)),
                                   ("Not sooner than November 9, 2027", ("2027-11-09", True)), ("2027-01-14", ("2027-01-14", False)),
                                   ("N/A", (None, False))])
def test_parse_date(s, out):
    assert parse_date(s) == out


def test_parse_recorded_pages():
    oai = parse_page((FIX / "deprecations_openai_2026-12-19.html").read_text(), "openai", "u")
    anth = parse_page((FIX / "deprecations_anthropic_2026-12-19.html").read_text(), "anthropic", "u")
    assert len(oai) > 100 and len(anth) > 10
    g = next(r for r in oai if r["model"] == "gpt-4o")
    assert g["retire_at"] == "2027-01-14" and g["announced_at"] == "2026-10-14"
    o = next(r for r in anth if r["model"] == "claude-opus-4-5-20251101")
    assert o["retire_at"] == "2027-01-22" and o["replacement"] == "claude-opus-5-5"
    assert all(r["model"] not in ("claude-fable-5-2",) for r in anth)  # 'Active' 행은 빠진다


def test_find_usage_kinds_and_alias():
    hits = find_usage(ROOT / "domain" / "apikey_guard" / "data" / "repos" / "hackathon-app", "gpt-4o")
    assert {h["kind"] for h in hits} == {"doc", "comment", "code"}
    assert len([h for h in hits if h["kind"] == "code"]) == 2
    assert find_usage(ROOT / "domain" / "apikey_guard" / "data" / "repos" / "hackathon-app", "gpt-4") == []  # 경계 일치


def test_deprecations_change_detection():
    html = (FIX / "deprecations_openai_2026-12-19.html").read_text()
    t = FakeTransport({"https://developers.openai.com/": [(200, {"ETag": "e1"}, html), (304, {}, b""), (200, {"ETag": "e2"}, html)]})
    c = Deprecations({"pages": [{"provider": "openai", "url": "https://developers.openai.com/api/docs/deprecations"}],
                      "scan_repos": [{"name": "hackathon-app", "path": str(ROOT / "domain/apikey_guard/data/repos/hackathon-app")}]},
                     http=HttpClient("d", transport=t, sleep=lambda s: None, rate_per_min=6000))
    r1 = c.poll({})
    notices = [i for i in r1.items if i.source == "deprecation_notice"]
    assert {i.payload["model"] for i in notices} >= {"gpt-4o", "gpt-realtime"}
    n = next(i for i in notices if i.payload["model"] == "gpt-4o")
    assert n.payload["repo"] == "hackathon-app" and n.payload["retire_at"] == "2027-01-14"
    assert any(i.source == "_page" for i in r1.items)
    r2 = c.poll(r1.cursor)  # 304
    assert r2.items == [] and r2.meta["pages"]["openai"]["status"] == 304
    r3 = c.poll(r2.cursor)  # 내용이 같으면 행 변경 없음
    assert [i for i in r3.items if i.source == "deprecation_notice"] == []
    assert t.calls[1]["headers"].get("If-None-Match") == "e1"


# ---------- 사용량 ----------

def test_usage_disabled_without_admin_key(monkeypatch):
    monkeypatch.delenv("OPENAI_ADMIN_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_ADMIN_KEY", raising=False)
    ok, why = OpenAIUsage({}).enabled()
    assert not ok and "OPENAI_ADMIN_KEY" in why
    assert AnthropicUsage({}).enabled()[0] is False


def test_openai_usage_parse(monkeypatch):
    monkeypatch.setenv("OPENAI_ADMIN_KEY", "admin-test")
    c = OpenAIUsage({"key_map": {"proj_grad": "openai-grad"}, "prices": {"gpt-4o": {"input": 2.5, "output": 10.0}}, "krw_per_usd": 1400})
    hourly = c.parse_completions(fixture_json("openai_usage_completions.json")["data"])
    day, month = c.parse_costs(fixture_json("openai_costs.json")["data"])
    items = c.snapshots(hourly, day, month, None)
    assert len(items) == 2
    p = items[0].payload
    # 4M 입력 × 2.5 + 1.5M 출력 × 10 = 25 USD → 35,000원
    assert p["key_id"] == "openai-grad" and p["hour_cost_krw"] == 35000 and p["requests"] == 12400
    assert p["window_start"].endswith("+09:00") and items[0].item_key.startswith("usage:openai-grad:")
    assert p["month_to_date_krw"] == 37100


def test_openai_usage_poll_with_transport(monkeypatch):
    monkeypatch.setenv("OPENAI_ADMIN_KEY", "admin-test")
    t = FakeTransport({"https://api.openai.com/v1/organization/usage/completions": [(200, {}, fixture_json("openai_usage_completions.json"))],
                       "https://api.openai.com/v1/organization/costs": [(200, {}, fixture_json("openai_costs.json"))]})
    c = OpenAIUsage({}, http=HttpClient("o", transport=t, sleep=lambda s: None, rate_per_min=6000))
    res = c.poll({"last_end": "2026-12-19T02:00:00+09:00"})
    assert res.cursor["last_end"] >= "2026-12-19T02:00:00+09:00"
    assert t.calls[0]["headers"]["Authorization"] == "Bearer admin-test"


def test_openai_usage_forbidden(monkeypatch):
    monkeypatch.setenv("OPENAI_ADMIN_KEY", "bad")
    t = FakeTransport({"https://api.openai.com/": [(401, {}, {"error": "x"})]})
    c = OpenAIUsage({}, http=HttpClient("o", transport=t, sleep=lambda s: None, rate_per_min=6000))
    with pytest.raises(ConnectorUnavailable):
        c.poll({})


def test_anthropic_usage_parse(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_ADMIN_KEY", "admin-test")
    c = AnthropicUsage({"prices": {"claude-sonnet": {"input": 3.0, "output": 15.0}}, "krw_per_usd": 1400})
    hourly = c.parse_messages(fixture_json("anthropic_usage_messages.json")["data"])
    day, month = c.parse_costs(fixture_json("anthropic_cost_report.json")["data"])
    items = c.snapshots(hourly, day, month, None)
    p = items[0].payload
    assert p["hour_cost_krw"] == 8400  # 1M × 3 + 0.2M × 15 = 6 USD
    assert p["day_to_date_krw"] == int(612.40 / 100 * 1400)
    assert p["window_start"] == "2026-12-19T02:00:00+09:00"


# ---------- 캘린더 ----------

ICS = """BEGIN:VCALENDAR
BEGIN:VEVENT
SUMMARY:평가셋 500건
DTSTART;TZID=Asia/Seoul:20261222T140000
DTEND;TZID=Asia/Seoul:20261222T153000
DESCRIPTION:project: grad-project\\nkey: openai-grad
END:VEVENT
BEGIN:VEVENT
SUMMARY:리허설 접힌
  줄
DTSTART:20261223T050000Z
DTEND:20261223T070000Z
X-KEYJIGI-KEY:gemini-prod
END:VEVENT
BEGIN:VEVENT
SUMMARY:종일
DTSTART;VALUE=DATE:20261225
END:VEVENT
END:VCALENDAR
"""


def test_parse_ics():
    jobs = parse_ics(ICS)
    assert jobs[0] == {"title": "평가셋 500건", "project": "grad-project", "key_id": "openai-grad",
                       "start": "2026-12-22T14:00:00+09:00", "end": "2026-12-22T15:30:00+09:00", "uid": ""}
    assert jobs[1]["title"] == "리허설 접힌 줄" and jobs[1]["start"] == "2026-12-23T14:00:00+09:00" and jobs[1]["key_id"] == "gemini-prod"
    assert jobs[2]["start"] == "2026-12-25T00:00:00+09:00" and jobs[2]["end"] == "2026-12-25T01:00:00+09:00"


def test_calendar_connector_change_detection(tmp_path):
    f = tmp_path / "c.ics"
    f.write_text(ICS)
    c = CalendarICS({"path": str(f)})
    r1 = c.poll({})
    assert len(r1.items) == 1 and r1.items[0].source == "calendar" and len(r1.items[0].payload["jobs"]) == 3
    assert c.poll(r1.cursor).items == []
    f.write_text(ICS.replace("평가셋 500건", "평가셋 600건"))
    r3 = c.poll(r1.cursor)
    assert r3.items[0].revision == 2
    assert CalendarICS({"path": str(tmp_path / "none.ics")}).enabled()[0] is False


def test_find_usage_boundaries_and_exclude(tmp_path):
    from agent_core.live.connectors.deprecations import find_usage, repo_index
    (tmp_path / "src").mkdir()
    (tmp_path / "skip").mkdir()
    (tmp_path / "src" / "a.py").write_text('M1 = "gpt-5"\nM2 = "gpt-5.4"\nM3 = "gpt-4o-mini"\nM4 = "claude-opus-4-5"\n', encoding="utf-8")
    (tmp_path / "skip" / "b.py").write_text('X = "gpt-5"\n', encoding="utf-8")
    idx = repo_index(tmp_path, ["skip/"])
    hits = find_usage(tmp_path, "gpt-5", index=idx)
    assert [(h["path"], h["line"]) for h in hits] == [("src/a.py", 1)]  # gpt-5.4 와 제외 폴더는 빠진다
    assert find_usage(tmp_path, "gpt-4o", index=idx) == []  # gpt-4o-mini 는 다른 모델
    assert [h["line"] for h in find_usage(tmp_path, "claude-opus-4-5-20251101", index=idx)] == [4]  # 날짜 없는 별칭


def test_pr_draft_uses_registered_repo_path(tmp_path):
    from agent_core.domain_loader import load_domain
    load_domain("apikey_guard")  # 도메인 폴더를 가져오기 경로에 올린다
    import akg_outputs
    root = tmp_path / "realrepo"
    (root / "app").mkdir(parents=True)
    (root / "app" / "llm.py").write_text('MODEL = "claude-opus-4-5"\n', encoding="utf-8")
    akg_outputs.REPO_PATHS["realrepo"] = root
    try:
        assert akg_outputs.repo_root("realrepo") == root
        assert akg_outputs.repo_root("hackathon-app") == akg_outputs.REPOS / "hackathon-app"
    finally:
        akg_outputs.REPO_PATHS.pop("realrepo", None)


def test_ledger_forget_event(tmp_path):
    from agent_core.ledger import Ledger
    led = Ledger(tmp_path / "l.sqlite")
    led.db.execute("INSERT INTO sources(event_id, item_key, revision, content_sha256) VALUES (?,?,?,?)", ("X1", "k", 1, "h"))
    led.db.commit()
    led.forget_event("X1")
    assert led.db.execute("SELECT COUNT(*) FROM sources WHERE event_id='X1'").fetchone()[0] == 0
