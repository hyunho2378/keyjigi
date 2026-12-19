"""로컬 git 저장소 커밋 스캔 커넥터.

새 커밋마다 `git show --unified=0` 의 추가된 줄만 gitleaks 규칙(masking.find_secrets)으로 검사한다.
커서는 저장소별 마지막 처리 커밋이다. 처음 보는 저장소는 최근 initial_depth 개 커밋부터 본다.
히스토리가 바뀌어(rebase) 커서 커밋이 사라지면 최근 커밋부터 다시 본다.
"""
from __future__ import annotations

import json
import re
import shutil
# git 만 고정 인자 목록으로 부른다
import subprocess  # nosec B404
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ...domain_loader import ROOT
from ...masking import find_secrets, mask_text
from ...security.envaudit import child_env
from .base import Connector, PollResult, RawItem

KST = timezone(timedelta(hours=9))
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
MAX_DIFF_BYTES = 2_000_000


def _git(path: Path, *args: str) -> str:
    # 자식 프로세스에는 비밀값 환경변수를 넘기지 않는다. 저장소 설정의 외부 명령(fsmonitor, pager)도 끈다
    git = shutil.which("git") or "/usr/bin/git"
    cp = subprocess.run([git, "-c", "core.fsmonitor=false", "-c", "core.pager=cat", "-C", str(path), *args],  # nosec B603  # nosemgrep: python.lang.security.audit.dangerous-subprocess-use-audit.dangerous-subprocess-use-audit
                        capture_output=True, text=True, timeout=60, env=child_env(), check=False)
    if cp.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:2])}: {cp.stderr.strip()[:200]}")
    return cp.stdout


def parse_show(text: str) -> tuple[dict, list[tuple[str, int, str]]]:
    """`git show --format=%H%x00%aI%x00%s --unified=0` 출력 → (커밋 정보, [(파일, 줄 번호, 추가된 줄)])."""
    head, _, diff = text.partition("\n")
    sha, at, subject = (head.split("\x00") + ["", "", ""])[:3]
    added: list[tuple[str, int, str]] = []
    path, line = "", 0
    for l in diff.splitlines():
        if l.startswith("+++ "):
            path = l[6:] if l.startswith("+++ b/") else ""
            continue
        m = HUNK.match(l)
        if m:
            line = int(m.group(1))
            continue
        if l.startswith("+") and path:
            added.append((path, line, l[1:]))
            line += 1
    return {"sha": sha, "at": at, "subject": subject}, added


def scan_commit(text: str) -> tuple[dict, list[dict]]:
    info, added = parse_show(text)
    findings = []
    for path, line, content in added:
        for f in find_secrets(content):
            findings.append({"path": path, "line": line, "rule": f.rule, "value": content[f.start:f.end],
                             "masked_line": mask_text(content)[:300], "fingerprint": f.value_sha256})
    return info, findings


class GitCommits(Connector):
    name = "git_commits"
    interval_s = 120

    def __init__(self, cfg: dict | None = None):
        super().__init__(cfg)
        self.repos = []
        for r in self.cfg.get("repos") or []:
            p = Path(r["path"]).expanduser()
            self.repos.append({**r, "path": p if p.is_absolute() else (ROOT / p).resolve()})
        self.depth = int(self.cfg.get("initial_depth", 30))

    def enabled(self) -> tuple[bool, str]:
        ok, why = super().enabled()
        if not ok:
            return ok, why
        live = [r for r in self.repos if (r["path"] / ".git").exists()]
        if not live:
            return False, "감시할 git 저장소가 없음(live.yaml connectors.git_commits.repos)"
        return True, ""

    def _new_commits(self, path: Path, last: str | None) -> list[str]:
        if last:
            try:
                _git(path, "merge-base", "--is-ancestor", last, "HEAD")
                return _git(path, "rev-list", "--reverse", f"{last}..HEAD").split()
            except RuntimeError:
                pass  # 히스토리가 바뀜: 최근 커밋부터
        return _git(path, "rev-list", "--reverse", f"--max-count={self.depth}", "HEAD").split()

    def poll(self, cursor: dict) -> PollResult:
        cursor = dict(cursor or {})
        items: list[RawItem] = []
        scanned = 0
        for r in self.repos:
            path, name = r["path"], r["name"]
            if not (path / ".git").exists():
                continue
            commits = self._new_commits(path, cursor.get(name))
            for sha in commits:
                text = _git(path, "show", "--no-color", "--unified=0", "--format=%H%x00%aI%x00%s", sha)[:MAX_DIFF_BYTES]
                info, findings = scan_commit(text)
                scanned += 1
                for i, f in enumerate(findings, 1):
                    at = datetime.fromisoformat(info["at"]).astimezone(KST).isoformat(timespec="seconds")
                    payload = {"alert_number": f"local-{sha[:7]}-{i}", "repo": name, "visibility": r.get("visibility", "private"),
                               "path": f["path"], "line": f["line"], "commit": sha[:7], "commit_message": info["subject"][:200],
                               "secret_type": f["rule"], "secret": f["value"], "validity": "unknown",
                               "publicly_leaked": r.get("visibility") == "public", "origin": "local_git"}
                    body = json.dumps({"commit": sha, "path": f["path"], "line": f["line"], "rule": f["rule"],
                                       "masked_line": f["masked_line"]}, ensure_ascii=False)
                    items.append(RawItem(item_key=f"git:{name}:{sha[:12]}:{f['path']}:{f['line']}", revision=1, at=at,
                                         source="secret_scan", payload=payload, raw=f"{sha}|{f['path']}|{f['line']}|{f['fingerprint']}",
                                         masked_body=body, secrets=[f["fingerprint"]]))
                cursor[name] = sha
        return PollResult(items=items, cursor=cursor, note=f"커밋 {scanned}개 검사, 비밀값 후보 {len(items)}건",
                          meta={"commits_scanned": scanned})
