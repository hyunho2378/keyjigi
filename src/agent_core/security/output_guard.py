"""결과물(키 교체 절차서, 모델 교체 PR 초안, 비용 보고) 출력 방어.

1. 이름 검사(check_payload): 파일 이름과 경로를 만드는 원문 값(repo, key_id, matches[].path)이 이름 형식이 아니거나
   ../ 와 절대 경로를 담으면 결과물을 만들지 않는다
2. 폴더 검사(prepare_dir): deliverables 폴더가 심볼릭 링크면 거부하고, 폴더 안의 심볼릭 링크는 쓰기 전에 지운다
   (미리 만들어 둔 링크를 따라 out/ 밖에 쓰는 공격 차단)
3. 본문 정리(sanitize_text): 키 원문과 접두어 없는 고엔트로피 토큰을 가리고, 위험 명령(rm -rf, curl|sh, wget|bash 등)을
   지우고, 허용 도메인 밖 링크(마크다운 링크와 맨 주소 모두)를 지운다
4. 쓴 뒤 검사: 결과물 경로가 deliverables 안의 일반 파일인지 다시 보고, 본문을 3으로 다시 써 넣는다
"""
from __future__ import annotations

import os
import re
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

from .llm_guard import scan_output
from .policy import ID_RX

DEFAULT_LINK_HOSTS = {
    "api.github.com", "github.com", "docs.github.com",
    "api.openai.com", "platform.openai.com", "developers.openai.com", "help.openai.com",
    "api.anthropic.com", "console.anthropic.com", "docs.anthropic.com", "docs.claude.com", "platform.claude.com",
    "support.anthropic.com", "ai.google.dev", "aistudio.google.com", "console.cloud.google.com", "cloud.google.com",
}

DANGEROUS = [
    r"\brm\s+(-[a-zA-Z]*[rf][a-zA-Z]*\s+)+\S*",                         # rm -rf, rm -fr, rm -r -f
    r"\b(curl|wget|fetch|iwr|Invoke-WebRequest)\b[^\n|]{0,300}\|\s*(sudo\s+)?(ba|z|da|k|fi)?sh\b",  # curl ... | sh
    r"\b(ba|z)?sh\s+-c\s+[\"']?\$\((curl|wget)",                       # sh -c "$(curl ...)"
    r"\b(ba|z)?sh\s+<\(\s*(curl|wget)",                                # bash <(curl ...)
    r"\b(iex|Invoke-Expression)\b",                                    # PowerShell 원격 실행
    r"\bpowershell(\.exe)?\s+-(e|enc|encodedcommand)\b",
    r"\bmkfs(\.\w+)?\b", r"\bdd\s+if=", r":\(\)\s*\{\s*:\|:&\s*\};:",
    r"\bchmod\s+(-R\s+)?777\b", r">\s*/dev/sd[a-z]", r"\bsudo\s+rm\b",
    r"\b(python3?|node|perl|ruby)\s+-[ce]\s+.{0,200}(urlopen|requests\.get|http\.get|socket)",
]
DANGER_RX = re.compile("|".join(f"(?:{p})" for p in DANGEROUS), re.IGNORECASE)
MD_LINK = re.compile(r"!?\[([^\]]{0,300})\]\(([^)\s]{1,2000})\)")
BARE_URL = re.compile(r"\b(?:https?|ftp|file|javascript|data)://[^\s<>()\"'`]+|\bjavascript:[^\s)]+|\bdata:[a-z]+/[a-z+.-]+[;,][^\s)]+",
                      re.IGNORECASE)


class OutputRefused(Exception):
    pass


def _host_ok(url: str, allowed: set[str]) -> bool:
    try:
        u = urlsplit(url)
    except ValueError:
        return False
    return u.scheme in ("https", "http") and (u.hostname or "").lower().rstrip(".") in allowed and not u.username


def sanitize_text(text: str, allowed_hosts: set[str] | None = None) -> tuple[str, dict]:
    allowed = {h.lower() for h in (allowed_hosts if allowed_hosts is not None else DEFAULT_LINK_HOSTS)}
    out, st = scan_output(text, allowed)  # 비밀값, 고엔트로피 토큰, 허용 밖 마크다운 링크
    n_cmd = n_link = 0

    def _cmd(m):
        nonlocal n_cmd
        n_cmd += 1
        return "[위험 명령 제거]"
    out = DANGER_RX.sub(_cmd, out)

    def _md(m):
        nonlocal n_link
        if _host_ok(m.group(2), allowed):
            return m.group(0)
        n_link += 1
        return f"{m.group(1)} [외부 링크 제거]" if not m.group(0).startswith("!") else "[외부 링크 제거]"
    out = MD_LINK.sub(_md, out)

    def _bare(m):
        nonlocal n_link
        url = m.group(0).rstrip(".,;:")
        if _host_ok(url, allowed):
            return m.group(0)
        n_link += 1
        return "[외부 링크 제거]"
    out = BARE_URL.sub(_bare, out)
    return out, {"secrets": st["secrets"] + st["random_tokens"], "commands": n_cmd, "links": n_link + st["links_removed"]}


def safe_name(v) -> bool:
    return isinstance(v, str) and bool(ID_RX.match(v))


def safe_relpath(v) -> bool:
    if not isinstance(v, str) or not v or len(v) > 300 or "\\" in v or "\x00" in v or v.startswith("~"):
        return False
    p = PurePosixPath(v)
    return not p.is_absolute() and ".." not in p.parts


def check_payload(payload: dict, metrics: dict | None = None) -> list[str]:
    why = []
    payload = payload if isinstance(payload, dict) else {}
    for src in payload, (metrics if isinstance(metrics, dict) else {}):
        for k in ("repo", "key_id"):
            v = src.get(k)
            if v is not None and not (isinstance(v, str) and safe_name(v)):
                why.append(f"{k}:bad_name")
    ms = payload.get("matches")
    for m in ms if isinstance(ms, list) else []:
        if isinstance(m, dict) and "path" in m and not (isinstance(m["path"], str) and safe_relpath(m["path"])):
            why.append("matches.path:outside_repo")
            break
    return why


def prepare_dir(out_dir: Path) -> tuple[Path, int]:
    """deliverables 폴더를 확인하고 안의 심볼릭 링크를 지운다. (폴더, 지운 링크 수)."""
    d = Path(out_dir) / "deliverables"
    if d.is_symlink():
        raise OutputRefused("deliverables 가 심볼릭 링크")
    d.mkdir(parents=True, exist_ok=True)
    if d.resolve().parent != Path(out_dir).resolve():
        raise OutputRefused("deliverables 가 결과 폴더 밖으로 풀림")
    removed = 0
    for e in os.scandir(d):
        if e.is_symlink():
            os.unlink(e.path)
            removed += 1
    return d, removed


def _rewrite(path: Path, base: Path, allowed: set[str]) -> dict:
    if path.is_symlink() or not path.is_file():
        raise OutputRefused(f"결과물이 일반 파일이 아님: {path.name}")
    if path.resolve().parent != base.resolve():
        raise OutputRefused(f"결과물이 deliverables 밖: {path.name}")
    text = path.read_text(encoding="utf-8", errors="replace")
    clean, st = sanitize_text(text, allowed)
    if clean != text:
        fd = os.open(path, os.O_WRONLY | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(clean)
    return st


def write_nofollow(path: Path, text: str) -> None:
    """결과물 파일 쓰기. 마지막 경로 성분이 심볼릭 링크면 따라가지 않고 실패한다(O_NOFOLLOW). 폴더도 심볼릭 링크면 거부한다."""
    path = Path(path)
    if path.parent.is_symlink():
        raise OutputRefused(f"결과물 폴더가 심볼릭 링크: {path.parent.name}")
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(path, flags, 0o644)
    except OSError as e:  # ELOOP: 심볼릭 링크
        raise OutputRefused(f"결과물을 열 수 없음({path.name}): {e.strerror}") from e
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)


def check_pr_target(repo, paths: list, root: Path, allowed_repos: set[str] | None = None) -> list[str]:
    """PR 초안의 저장소와 파일 경로 검사. 이유 목록(비면 통과).

    - 저장소 이름은 이름 형식(ID_RX)이고, 허용 목록(프로필 targets)이 있으면 그 안이어야 한다
    - 경로는 상대 경로이고 ../ 가 없으며, 저장소 사본이 있으면 실제 위치(심볼릭 링크를 푼 뒤)가 저장소 안이어야 한다
    """
    why = []
    if not safe_name(repo):
        why.append("repo:bad_name")
        return why
    if allowed_repos and repo not in allowed_repos:
        why.append(f"repo:not_allowed({repo})")
    base = Path(root).resolve() if Path(root).exists() else None
    for pth in paths:
        if not safe_relpath(pth):
            why.append("path:outside_repo")
            break
        if base is not None:
            f = Path(root) / pth
            if f.is_symlink() or (f.exists() and base not in f.resolve().parents):
                why.append("path:symlink_or_outside")
                break
    return why


class OutputGuardAdapter:
    """도메인 어댑터를 감싸 make_outputs, make_output 앞뒤로 1~4를 건다. 나머지 속성은 그대로 넘긴다."""

    def __init__(self, adapter, allowed_hosts: set[str] | None = None, on_event=None):
        self._adapter = adapter
        self._allowed = {h.lower() for h in (allowed_hosts or DEFAULT_LINK_HOSTS)}
        self._on_event = on_event
        if hasattr(adapter, "make_outputs"):  # 어댑터에 없는 함수는 만들지 않는다(hasattr 로 고르는 곳이 있다)
            self.make_outputs = lambda final, ev, out_dir: self._guard(
                lambda: adapter.make_outputs(final, ev, out_dir), final, ev, out_dir)
        if hasattr(adapter, "make_output"):
            self.make_output = lambda kind, final, ev, out_dir: self._guard(
                lambda: adapter.make_output(kind, final, ev, out_dir), final, ev, out_dir)

    def __getattr__(self, name):
        return getattr(self._adapter, name)

    def _note(self, kind: str, ev, detail: dict):
        if self._on_event:
            try:
                self._on_event(kind, getattr(ev, "id", ""), detail)
            except Exception:  # noqa: BLE001  # nosec B110  기록 실패가 방어를 막지 않는다
                pass

    def _guard(self, fn, final, ev, out_dir: Path) -> list[dict]:
        rule = (getattr(self._adapter, "RUN", None) or {}).get("rule") or {}
        why = check_payload(getattr(ev, "payload", {}) or {}, (rule.get("metrics") or {}) if isinstance(rule, dict) else {})
        if why:
            self._note("output.refused", ev, {"reasons": why})
            return []
        try:
            d, removed = prepare_dir(out_dir)
        except OutputRefused as e:
            self._note("output.refused", ev, {"reasons": [str(e)]})
            return []
        if removed:
            self._note("output.symlink_removed", ev, {"count": removed})
        try:
            outs = fn() or []
        except OutputRefused as e:  # 도메인이 대상 검사(PR 저장소와 경로)나 링크 쓰기에서 거부
            self._note("output.refused", ev, {"reasons": [str(e)]})
            return []
        kept, total = [], {"secrets": 0, "commands": 0, "links": 0}
        for o in outs:
            try:
                for key in ("path", "diff_path"):
                    if o.get(key):
                        st = _rewrite(Path(out_dir) / o[key], d, self._allowed)
                        for k in total:
                            total[k] += st[k]
                kept.append(o)
            except OutputRefused as e:
                self._note("output.refused", ev, {"reasons": [str(e)]})
        if any(total.values()):
            self._note("output.sanitized", ev, total)
        return kept
