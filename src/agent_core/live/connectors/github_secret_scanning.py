"""깃허브 비밀값 스캔 경보 커넥터(읽기 전용).

엔드포인트: GET /repos/{owner}/{repo}/secret-scanning/alerts, GET {alert.locations_url}, GET /repos/{owner}/{repo}
토큰: GITHUB_TOKEN 환경변수, 없으면 `gh auth token`(이 맥의 gh 로그인)을 재사용한다. 토큰은 기록에 남기지 않는다.
조건부 요청(ETag)으로 바뀐 것이 없으면 304를 받고 속도 제한을 아낀다. 경보마다 updated_at 을 커서에 두어
상태가 바뀐 경보만 새 리비전으로 넣는다.
"""
from __future__ import annotations

import json
import os
import re
import shutil
# gh auth token 만 부른다
import subprocess  # nosec B404
from datetime import datetime, timedelta, timezone

from ...masking import mask_text
from ..http import HttpClient
from .base import Connector, ConnectorUnavailable, PollResult, RawItem

API = "https://api.github.com"
KST = timezone(timedelta(hours=9))


def gh_token() -> str | None:
    if os.getenv("GITHUB_TOKEN"):
        return os.environ["GITHUB_TOKEN"]
    gh = shutil.which("gh") or ("/opt/homebrew/bin/gh" if os.path.exists("/opt/homebrew/bin/gh") else None)
    if not gh:
        return None
    try:
        cp = subprocess.run([gh, "auth", "token"], capture_output=True, text=True, timeout=10, check=False)  # nosec B603 # nosemgrep
        return cp.stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        return None


def to_kst(s: str | None) -> str:
    if not s:
        return datetime.now(KST).isoformat(timespec="seconds")
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(KST).isoformat(timespec="seconds")


def _next_link(link: str) -> str | None:
    m = re.search(r'<([^>]+)>;\s*rel="next"', link or "")
    return m.group(1) if m else None


def alert_payload(alert: dict, repo: str, visibility: str, loc: dict | None) -> dict:
    """GitHub 경보 1건을 키지기 secret_scan 원문 형식으로 바꾼다."""
    d = (loc or {}).get("details") or {}
    return {
        "alert_number": alert["number"],
        "repo": repo.split("/")[-1],
        "repo_full": repo,
        "visibility": visibility,
        "path": d.get("path", "(위치 없음)"),
        "line": d.get("start_line", 0),
        "commit": (d.get("commit_sha") or "")[:7],
        "commit_message": "",
        "secret_type": alert.get("secret_type", ""),
        "secret": alert.get("secret") or "",
        "validity": alert.get("validity") or "unknown",
        "publicly_leaked": bool(alert.get("publicly_leaked")),
        "state": alert.get("state"),
        "html_url": alert.get("html_url", ""),
        "origin": "github_secret_scanning",
    }


def masked_alert_body(alert: dict) -> str:
    a = {k: v for k, v in alert.items() if k not in ("secret",)}
    return mask_text(json.dumps(a, ensure_ascii=False, sort_keys=True))


class GitHubSecretScanning(Connector):
    name = "github_secret_scanning"
    interval_s = 900

    def __init__(self, cfg: dict | None = None, http: HttpClient | None = None, token_fn=gh_token):
        super().__init__(cfg)
        self.repos: list[str] = list(self.cfg.get("repos") or [])
        self.http = http or HttpClient(self.name, rate_per_min=float(self.cfg.get("rate_per_min", 30)))
        self.token_fn = token_fn
        self._token: str | None = None

    def enabled(self) -> tuple[bool, str]:
        ok, why = super().enabled()
        if not ok:
            return ok, why
        if not self.repos:
            return False, "감시할 저장소가 없음(live.yaml connectors.github_secret_scanning.repos)"
        self._token = self._token or self.token_fn()
        if not self._token:
            return False, "깃허브 토큰 없음(GITHUB_TOKEN 또는 gh auth login)"
        return True, ""

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._token}", "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28"}

    def _visibility(self, repo: str, cur: dict) -> str:
        if cur.get("visibility"):
            return cur["visibility"]
        r = self.http.get(f"{API}/repos/{repo}", headers=self._headers())
        vis = (r.json() or {}).get("visibility", "private") if r.status == 200 else "private"
        cur["visibility"] = vis
        return vis

    def poll(self, cursor: dict) -> PollResult:
        cursor = json.loads(json.dumps(cursor or {}))
        items: list[RawItem] = []
        last_status, remaining, notes = None, None, []
        for repo in self.repos:
            cur = cursor.setdefault(repo, {"etag": None, "seen": {}})
            url = f"{API}/repos/{repo}/secret-scanning/alerts?state=open&per_page=100&sort=updated&direction=asc"
            first = True
            while url:
                r = self.http.get(url, headers=self._headers(), etag=cur.get("etag") if first else None)
                last_status = r.status
                rr = r.header("X-RateLimit-Remaining")
                remaining = int(rr) if rr.isdigit() else remaining
                if r.status == 304:
                    notes.append(f"{repo}: 바뀐 것 없음(304)")
                    break
                if r.status == 404:
                    raise ConnectorUnavailable("unavailable", f"{repo}: 비밀값 스캔이 꺼져 있거나 저장소가 없음(404)", 404)
                if r.status in (401, 403):
                    raise ConnectorUnavailable("forbidden", f"{repo}: 권한 없음({r.status})", r.status)
                if r.status != 200:
                    raise RuntimeError(f"{repo}: HTTP {r.status}")
                if first:
                    cur["etag"] = r.header("ETag") or None
                alerts = r.json() or []
                vis = self._visibility(repo, cur) if alerts else cur.get("visibility", "")
                for a in alerts:
                    n = str(a["number"])
                    prev = cur["seen"].get(n) or {}
                    if prev.get("updated_at") == a.get("updated_at"):
                        continue
                    loc = None
                    if a.get("locations_url"):
                        lr = self.http.get(a["locations_url"], headers=self._headers())
                        locs = lr.json() if lr.status == 200 else []
                        loc = next((x for x in locs if x.get("type") == "commit"), locs[0] if locs else None)
                    rev = int(prev.get("rev", 0)) + 1
                    cur["seen"][n] = {"updated_at": a.get("updated_at"), "rev": rev}
                    items.append(RawItem(item_key=f"gh:{repo}:alert-{n}", revision=rev,
                                         at=to_kst(a.get("updated_at") or a.get("created_at")), source="secret_scan",
                                         payload=alert_payload(a, repo, vis, loc),
                                         raw=json.dumps(a, sort_keys=True), masked_body=masked_alert_body(a)))
                notes.append(f"{repo}: 열린 경보 {len(alerts)}건")
                url, first = _next_link(r.header("Link")), False
        return PollResult(items=items, cursor=cursor, http_status=last_status, rate_remaining=remaining,
                          note="; ".join(notes))
