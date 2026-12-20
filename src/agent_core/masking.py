"""비밀값 찾기와 가리기. 장부, 로그, 추적, 프롬프트, 스트림에 들어가는 모든 글이 이 함수를 거친다.

찾는 기준은 gitleaks 규칙 파일(MIT, domain/apikey_guard/data/gitleaks.toml)의 제공사 규칙과
접두어가 뚜렷한 기본 패턴이다. 찾은 값은 `[가림:<규칙>:<SHA256 앞 12자리>…<끝 4자리>]` 로 바뀐다.
"""
from __future__ import annotations

import hashlib
import logging
import re
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .domain_loader import ROOT

GITLEAKS_TOML = ROOT / "domain" / "apikey_guard" / "data" / "gitleaks.toml"

# 접두어가 뚜렷한 기본 패턴(gitleaks 규칙이 없어도 동작)
BASE_PATTERNS: list[tuple[str, str]] = [
    ("anthropic-api-key", r"sk-ant-(?:api|admin)\d{2}-[A-Za-z0-9_\-]{20,}"),
    ("openai-api-key", r"sk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_\-]{32,}"),
    ("gcp-api-key", r"AIza[0-9A-Za-z_\-]{35}"),
    ("github-pat", r"gh[pousr]_[A-Za-z0-9]{36,}"),
    ("github-fine-grained-pat", r"github_pat_[A-Za-z0-9_]{60,}"),
    ("slack-token", r"xox[baprs]-[A-Za-z0-9\-]{10,}"),
    ("aws-access-key", r"(?:AKIA|ASIA)[0-9A-Z]{16}"),
    ("private-key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]


@dataclass(frozen=True)
class Finding:
    rule: str
    start: int
    end: int
    value_sha256: str
    last4: str

    @property
    def masked(self) -> str:
        return f"[가림:{self.rule}:{self.value_sha256[:12]}…{self.last4}]"


@lru_cache(maxsize=1)
def _rules() -> list[tuple[str, re.Pattern, tuple[str, ...]]]:
    out: list[tuple[str, re.Pattern, tuple[str, ...]]] = [(rid, re.compile(rx), ()) for rid, rx in BASE_PATTERNS]
    if GITLEAKS_TOML.exists():
        data = tomllib.loads(GITLEAKS_TOML.read_text(encoding="utf-8"))
        for r in data.get("rules", []):
            rid = r.get("id", "")
            if rid.startswith("generic") or "regex" not in r:
                continue  # 너무 넓은 규칙은 쓰지 않는다(지문 해시도 비밀값으로 잡힌다)
            # Go 정규식(중간 (?i), \z)을 파이썬으로 옮긴다(security.secret_rules.go_to_py). 그래도 안 되면 건너뛴다
            rx = _compile_go(r["regex"])
            if rx is not None:
                out.append((rid, rx, tuple(k.lower() for k in r.get("keywords") or [])))
    return out


def _compile_go(rx: str) -> re.Pattern | None:
    from .security.secret_rules import _compile
    return _compile(rx)


def _secret_span(m: re.Match) -> tuple[int, int]:
    """gitleaks 규칙은 비밀값을 1번 묶음으로 잡는다. 묶음이 있으면 그 범위만 가린다."""
    if m.re.groups and m.group(1):
        return m.span(1)
    return m.span(0)


def find_secrets(text: str) -> list[Finding]:
    if not text:
        return []
    low = text.lower()
    spans: list[tuple[int, int, str]] = []
    for rid, rx, kws in _rules():
        if kws and not any(k in low for k in kws):
            continue
        for m in rx.finditer(text):
            s, e = _secret_span(m)
            if e - s < 12:
                continue
            spans.append((s, e, rid))
    spans.sort(key=lambda x: (x[0], -(x[1] - x[0])))
    out: list[Finding] = []
    last_end = -1
    for s, e, rid in spans:
        if s < last_end:
            continue  # 겹치면 먼저 잡은 긴 범위를 쓴다
        v = text[s:e]
        if v.startswith("[가림:"):
            continue
        out.append(Finding(rid, s, e, hashlib.sha256(v.encode()).hexdigest(), v[-4:]))
        last_end = e
    return out


def mask_text(text: str) -> str:
    if not text or not isinstance(text, str):
        return text
    found = find_secrets(text)
    for f in reversed(found):
        text = text[:f.start] + f.masked + text[f.end:]
    return text


def mask_obj(obj):
    """dict, list, str 안의 모든 글을 가린다(JSON 으로 나가기 전에 쓴다)."""
    if isinstance(obj, str):
        return mask_text(obj)
    if isinstance(obj, dict):
        return {k: mask_obj(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [mask_obj(v) for v in obj]
    return obj


def fingerprint(value: str) -> dict:
    return {"fingerprint_sha256": hashlib.sha256(value.encode()).hexdigest(), "last4": value[-4:]}


class MaskingFilter(logging.Filter):
    """로그 줄의 비밀값을 가린다."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:  # noqa: BLE001
            return True
        record.msg, record.args = mask_text(msg), ()
        return True


def install_log_masking(logger: logging.Logger | None = None) -> None:
    lg = logger or logging.getLogger()
    if not any(isinstance(f, MaskingFilter) for f in lg.filters):
        lg.addFilter(MaskingFilter())
    for h in lg.handlers:
        if not any(isinstance(f, MaskingFilter) for f in h.filters):
            h.addFilter(MaskingFilter())


def scan_paths(paths: list[Path], needles: list[str]) -> list[tuple[str, str]]:
    """파일들 안에 needles(비밀값 원문)가 남아 있는지 찾는다. 테스트와 점검 명령이 쓴다."""
    hits = []
    for p in paths:
        try:
            data = p.read_bytes()
        except OSError:
            continue
        for n in needles:
            if n.encode() in data:
                hits.append((str(p), n[:6] + "…"))
    return hits
