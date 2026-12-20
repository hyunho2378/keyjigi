"""깃허브 토큰 분리: 감시는 읽기 전용 토큰, PR 실행은 샌드박스 저장소 1곳용 토큰.

| 쓰임 | 환경변수 | 권장 범위 | 없으면 |
|---|---|---|---|
| 감시(비밀값 스캔 경보, 저장소 공개 여부 읽기) | KEYJIGI_GH_READ_TOKEN | fine-grained, 대상 저장소만, Secret scanning alerts: Read, Metadata: Read | GITHUB_TOKEN, 그다음 gh 로그인 토큰. 경고 기록 |
| 승인된 모델 교체 draft PR | KEYJIGI_GH_PR_TOKEN | fine-grained, 샌드박스 저장소 1곳만, Contents: Read and write, Pull requests: Read and write, Metadata: Read | gh 로그인 토큰. 경고 기록 |

gh 로그인 토큰(gh auth token)은 보통 repo, workflow 처럼 모든 저장소에 쓰기 권한이 있는 넓은 토큰이다. 그래서 대신 쓸 때마다
WARNINGS 에 경고를 남기고(값은 남기지 않는다), 호출한 쪽이 감사 로그나 실행 기록에 옮긴다. 발급 방법은 docs/security.md 11절.
"""
from __future__ import annotations

import os
import shutil
import subprocess  # nosec B404  # gh auth token 만 부른다
from datetime import datetime

READ_ENV = "KEYJIGI_GH_READ_TOKEN"
PR_ENV = "KEYJIGI_GH_PR_TOKEN"
WARNINGS: list[dict] = []  # {at, use, source, message}. 토큰 값은 넣지 않는다


def gh_path() -> str | None:
    return shutil.which("gh") or ("/opt/homebrew/bin/gh" if os.path.exists("/opt/homebrew/bin/gh") else None)


def _gh_login_token() -> str | None:
    gh = gh_path()
    if not gh:
        return None
    try:
        cp = subprocess.run([gh, "auth", "token"], capture_output=True, text=True, timeout=10, check=False,  # nosec B603 # nosemgrep
                            env={k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN")})
        return cp.stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        return None


def _warn(use: str, source: str, message: str) -> None:
    w = {"at": datetime.now().astimezone().isoformat(timespec="seconds"), "use": use, "source": source, "message": message}
    WARNINGS.append(w)
    del WARNINGS[:-50]
    import logging
    logging.getLogger("keyjigi.gh").warning("%s: %s", use, message)


def token_for(use: str, *, login=None) -> tuple[str | None, str]:
    """use 는 'read'(감시) 또는 'pr'(PR 실행). (토큰, 출처 이름). 출처는 기록용이고 토큰 값은 기록하지 않는다."""
    login = login or _gh_login_token
    if use == "read":
        if os.getenv(READ_ENV):
            return os.environ[READ_ENV], READ_ENV
        if os.getenv("GITHUB_TOKEN"):
            _warn("read", "GITHUB_TOKEN", f"{READ_ENV} 가 없어 GITHUB_TOKEN 을 쓴다. 읽기 전용 fine-grained 토큰을 권장한다")
            return os.environ["GITHUB_TOKEN"], "GITHUB_TOKEN"
        tok = login()
        if tok:
            _warn("read", "gh_login", f"{READ_ENV} 가 없어 gh 로그인 토큰(쓰기 범위가 넓을 수 있음)으로 감시한다")
            return tok, "gh_login"
        return None, "none"
    if use == "pr":
        if os.getenv(PR_ENV):
            return os.environ[PR_ENV], PR_ENV
        tok = login()
        if tok:
            _warn("pr", "gh_login", f"{PR_ENV} 가 없어 gh 로그인 토큰(모든 저장소 쓰기 범위일 수 있음)으로 PR 을 연다")
            return tok, "gh_login"
        return None, "none"
    raise ValueError(f"모르는 토큰 쓰임: {use}")


def read_token() -> str | None:
    """감시 커넥터용(github_secret_scanning.GithubSecretScanning token_fn)."""
    return token_for("read")[0]


def pr_env(base: dict | None = None) -> tuple[dict, str]:
    """gh CLI 자식 프로세스 환경. PR 토큰이 있으면 GH_TOKEN 으로 넣는다(gh 는 GH_TOKEN 을 로그인보다 먼저 쓴다).

    없으면 GH_TOKEN, GITHUB_TOKEN 을 빼서 gh 로그인을 쓰게 하고 경고를 남긴다. (환경, 출처)."""
    env = {k: v for k, v in (base if base is not None else os.environ).items() if k not in ("GH_TOKEN", "GITHUB_TOKEN", READ_ENV)}
    if os.getenv(PR_ENV):
        env["GH_TOKEN"] = os.environ[PR_ENV]
        env.pop(PR_ENV, None)
        return env, PR_ENV
    env.pop(PR_ENV, None)
    _warn("pr", "gh_login", f"{PR_ENV} 가 없어 gh 로그인 토큰(모든 저장소 쓰기 범위일 수 있음)으로 PR 을 연다")
    return env, "gh_login"
