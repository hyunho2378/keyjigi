"""실제 행동 실행기: 승인된 모델 교체 PR을 GitHub 에 draft 로 연다(gh CLI).

- 허용 목록(domain/apikey_guard/live.yaml 의 real_actions.github_pr.allowlist)에 있는 저장소에만 연다. 목록 밖이면 실행하지 않는다.
- 흐름: 기본 브랜치 SHA 조회, 새 브랜치 생성, 바꿀 파일마다 내용 조회와 교체 커밋, draft PR 생성.
- 멱등: 같은 브랜치에 열린 PR이 있으면 새로 만들지 않고 그 주소를 돌려준다.
- 토큰은 PR 전용 토큰(KEYJIGI_GH_PR_TOKEN, 샌드박스 저장소 1곳만 쓰는 fine-grained 토큰)을 GH_TOKEN 으로 넘긴다.
  없으면 gh 로그인을 쓰고 경고를 기록한다(gh_tokens.pr_env). 토큰 값은 기록에 남기지 않는다. gh 출력은 주소와 상태만 남긴다.
- 키 폐기와 한도 변경은 실제로 하지 않는다. 그 행동은 제공사 콘솔 바로가기와 절차서까지 만든다(provider_console.py).
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess  # nosec B404  # gh CLI 만 부른다
from pathlib import Path
from typing import Callable

Runner = Callable[[list[str], str | None], tuple[int, str]]


def gh_path() -> str | None:
    return shutil.which("gh") or ("/opt/homebrew/bin/gh" if os.path.exists("/opt/homebrew/bin/gh") else None)


def _run(args: list[str], stdin: str | None = None) -> tuple[int, str]:
    gh = gh_path()
    if not gh:
        return 127, "gh 없음"
    from .gh_tokens import pr_env
    env, _ = pr_env()
    cp = subprocess.run([gh, *args], input=stdin, capture_output=True, text=True, timeout=60, check=False, env=env)  # nosec B603  # nosemgrep: python.lang.security.audit.dangerous-subprocess-use-audit.dangerous-subprocess-use-audit
    return cp.returncode, (cp.stdout or cp.stderr or "").strip()


class GithubPR:
    def __init__(self, allowlist: list[str], run: Runner | None = None):
        self.allow = set(allowlist or [])
        self.run = run or _run

    def _api(self, path: str, method: str = "GET", body: dict | None = None) -> dict:
        args = ["api", path, "-X", method]
        if body is not None:
            args += ["--input", "-"]
        code, out = self.run(args, json.dumps(body) if body is not None else None)
        if code != 0:
            raise RuntimeError(f"gh api {method} {path} 실패({code}): {out[:200]}")
        return json.loads(out) if out else {}

    def open_draft(self, *, repo: str, branch: str, title: str, body: str, replace: dict[str, list[tuple[str, str]]],
                   base: str = "main") -> dict:
        """replace: 경로마다 (바꿀 글, 새 글) 목록. 돌려주는 값: {status, url, number, branch, files}."""
        if repo not in self.allow:
            return {"status": "blocked", "reason": f"허용 목록 밖 저장소({repo})"}
        from .gh_tokens import PR_ENV, WARNINGS
        token_source = PR_ENV if os.getenv(PR_ENV) else "gh_login"
        if token_source == PR_ENV and len(self.allow) != 1:
            WARNINGS.append({"use": "pr", "source": PR_ENV, "message": f"PR 토큰은 샌드박스 저장소 1곳용인데 허용 목록이 {len(self.allow)}곳"})
        res = self._open(repo=repo, branch=branch, title=title, body=body, replace=replace, base=base)
        res["token_source"] = token_source
        if token_source != PR_ENV:
            res["token_warning"] = f"{PR_ENV} 없음, gh 로그인 토큰 사용"
        return res

    def _open(self, *, repo: str, branch: str, title: str, body: str, replace: dict[str, list[tuple[str, str]]],
              base: str) -> dict:
        if not re.fullmatch(r"[A-Za-z0-9._/-]+", branch):
            return {"status": "blocked", "reason": "브랜치 이름 형식 오류"}
        code, out = self.run(["pr", "list", "--repo", repo, "--head", branch, "--state", "open", "--json", "url,number"], None)
        if code == 0 and out and json.loads(out):
            pr = json.loads(out)[0]
            return {"status": "sent", "url": pr["url"], "number": pr["number"], "branch": branch, "duplicate": True}
        sha = self._api(f"repos/{repo}/git/ref/heads/{base}")["object"]["sha"]
        try:
            self._api(f"repos/{repo}/git/refs", "POST", {"ref": f"refs/heads/{branch}", "sha": sha})
        except RuntimeError as e:
            if "Reference already exists" not in str(e):
                raise
        changed = []
        for path, pairs in replace.items():
            cur = self._api(f"repos/{repo}/contents/{path}?ref={branch}")
            text = base64.b64decode(cur["content"]).decode("utf-8")
            new = text
            for old, rep in pairs:
                new = new.replace(old, rep)
            if new == text:
                continue
            self._api(f"repos/{repo}/contents/{path}", "PUT", {
                "message": f"{title} ({path})", "branch": branch, "sha": cur["sha"],
                "content": base64.b64encode(new.encode("utf-8")).decode()})
            changed.append(path)
        if not changed:
            return {"status": "skipped", "reason": "바꿀 줄이 없음", "branch": branch}
        code, out = self.run(["pr", "create", "--repo", repo, "--draft", "--base", base, "--head", branch,
                              "--title", title, "--body-file", "-"], body)
        if code != 0:
            raise RuntimeError(f"gh pr create 실패({code}): {out[:200]}")
        url = out.strip().splitlines()[-1]
        num = int(url.rstrip("/").rsplit("/", 1)[-1]) if url.rstrip("/").rsplit("/", 1)[-1].isdigit() else None
        return {"status": "sent", "url": url, "number": num, "branch": branch, "files": changed}


def replacements_from_notice(payload: dict) -> dict[str, list[tuple[str, str]]]:
    """모델 종료 공지의 코드 호출 줄에서 따옴표로 감싼 모델 이름을 새 모델로 바꾸는 목록."""
    model, new = payload["model"], payload.get("replacement") or ""
    out: dict[str, list[tuple[str, str]]] = {}
    for m in payload.get("matches") or []:
        if m.get("kind") != "code" or not new:
            continue
        pairs = out.setdefault(m["path"], [])
        for q in ('"', "'"):
            pair = (f"{q}{model}{q}", f"{q}{new}{q}")
            if pair not in pairs:
                pairs.append(pair)
    return out


def load_config(path: Path) -> dict:
    import yaml
    if not path.exists():
        return {}
    return ((yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("real_actions") or {}).get("github_pr") or {}
