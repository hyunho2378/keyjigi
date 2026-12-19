"""환경변수 노출 점검과 자식 프로세스 환경 정리, 비밀 파일 권한 점검.

- audit_env: 이름이 비밀값처럼 생긴 변수(KEY, TOKEN, SECRET, PASSWORD 등)와 값이 비밀값 규칙에 걸리는 변수를
  이름과 지문 앞 12자리로만 보고한다. 값은 내보내지 않는다.
- child_env: 외부 명령(git, agy)에 넘길 환경에서 비밀값 변수를 뺀다. 자식 프로세스와 그 로그로 키가 번지는 길을 막는다.
- audit_files: 비밀 파일이 0600 보다 넓은 권한이면 보고한다.
"""
from __future__ import annotations

import os
import re
import stat
from pathlib import Path

from ..masking import find_secrets
from .detect import fingerprint

SECRET_NAME = re.compile(r"(?i)(^|_)(API_?KEY|KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIALS?|PRIVATE|AUTH|SESSION|COOKIE)($|_)")
SAFE_NAMES = {"SSH_AUTH_SOCK", "GPG_AGENT_INFO", "KEYJIGI_VAULT", "XPC_SERVICE_NAME", "TERM_SESSION_ID", "KEYJIGI_ANTHROPIC_ENV"}
CHILD_KEEP = {"PATH", "HOME", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "TMPDIR", "USER", "LOGNAME", "SHELL", "GIT_CONFIG_NOSYSTEM",
              "SYSTEMROOT", "COMSPEC"}


def is_secret_var(name: str, value: str) -> str | None:
    if name in SAFE_NAMES:
        return None
    if value and find_secrets(value):
        return "secret_value"
    if SECRET_NAME.search(name) and value and len(value) >= 8:
        return "secret_name"
    return None


def audit_env(environ: dict | None = None) -> list[dict]:
    env = os.environ if environ is None else environ
    out = []
    for k in sorted(env):
        kind = is_secret_var(k, env[k])
        if kind:
            out.append({"name": k, "kind": kind, "fingerprint12": fingerprint(env[k])[:12]})
    return out


def child_env(environ: dict | None = None, keep: set[str] | None = None) -> dict:
    """자식 프로세스용 최소 환경. 허용한 이름만 넘기고 비밀값처럼 보이는 값은 다시 거른다."""
    env = os.environ if environ is None else environ
    allow = CHILD_KEEP | (keep or set())
    return {k: v for k, v in env.items() if k in allow and not is_secret_var(k, v)}


def audit_files(paths: list[Path]) -> list[dict]:
    out = []
    for p in paths:
        p = Path(p).expanduser()
        if not p.exists():
            continue
        mode = stat.S_IMODE(p.stat().st_mode)
        if mode & 0o077:
            out.append({"path": str(p), "mode": oct(mode), "want": "0o600"})
    return out
