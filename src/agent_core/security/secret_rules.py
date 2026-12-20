"""gitleaks 규칙 파일(TOML)을 파이썬 정규식으로 옮기고, gitleaks 와 같은 거르기(엔트로피, 허용 목록)를 건다.

gitleaks 는 Go 정규식(RE2)을 쓴다. 파이썬 re 와 다른 2가지를 옮긴다.
1. 중간에 오는 전역 플래그 `X(?i)Y`: RE2 에서는 그 자리부터 감싼 묶음 끝까지 적용된다. 파이썬은 식 처음에만 허용하므로
   `X(?i:Y)` 로 바꾼다(묶음 끝을 괄호 깊이로 찾는다).
2. `\\z`(문자열 끝): 파이썬은 `\\Z`.
옮기지 못한 규칙 수는 rules_report() 로 본다(이전에는 25개 규칙을 조용히 건너뛰었다).

거르기(gitleaks detect/detect.go 와 같은 순서)
- entropy: 규칙에 값이 있으면 비밀값 부분의 섀넌 엔트로피가 그 값보다 작을 때 버린다
- allowlists: 규칙별 regexes(대상 secret|match|line), stopwords. 전역 [allowlist] 의 regexes, stopwords
"""
from __future__ import annotations

import re
import tomllib
import warnings
from dataclasses import dataclass, field
from pathlib import Path

from .detect import shannon_entropy

_FLAG = re.compile(r"\(\?([imsU]+)\)")


def go_to_py(rx: str) -> str:
    rx = rx.replace("\\z", "\\Z")
    out, i = [], 0
    while i < len(rx):
        if rx[i] == "\\":
            out.append(rx[i:i + 2])
            i += 2
            continue
        if rx[i] == "[":  # 문자 묶음 안은 그대로
            j = i + 1
            if j < len(rx) and rx[j] == "^":
                j += 1
            if j < len(rx) and rx[j] == "]":
                j += 1
            while j < len(rx) and rx[j] != "]":
                j += 2 if rx[j] == "\\" else 1
            out.append(rx[i:j + 1])
            i = j + 1
            continue
        m = _FLAG.match(rx, i)
        if m and i > 0:
            flags = m.group(1).replace("U", "")
            # 감싼 묶음의 끝을 찾는다
            depth, j = 0, m.end()
            while j < len(rx):
                c = rx[j]
                if c == "\\":
                    j += 2
                    continue
                if c == "[":
                    k = j + 1
                    if k < len(rx) and rx[k] == "^":
                        k += 1
                    if k < len(rx) and rx[k] == "]":
                        k += 1
                    while k < len(rx) and rx[k] != "]":
                        k += 2 if rx[k] == "\\" else 1
                    j = k + 1
                    continue
                if c == "(":
                    depth += 1
                elif c == ")":
                    if depth == 0:
                        break
                    depth -= 1
                j += 1
            inner = go_to_py(rx[m.end():j])
            out.append(f"(?{flags}:{inner})" if flags else f"(?:{inner})")
            i = j
            continue
        out.append(rx[i])
        i += 1
    return "".join(out)


@dataclass
class Allow:
    regexes: list[re.Pattern] = field(default_factory=list)
    stopwords: tuple[str, ...] = ()
    target: str = "secret"
    condition: str = "OR"

    def hit(self, secret: str, match: str, line: str) -> bool:
        tgt = {"match": match, "line": line}.get(self.target, secret)
        r = any(x.search(tgt) for x in self.regexes) if self.regexes else None
        s = any(w in secret.lower() for w in self.stopwords) if self.stopwords else None
        checks = [v for v in (r, s) if v is not None]
        if not checks:
            return False
        return all(checks) if self.condition.upper() == "AND" else any(checks)


@dataclass
class Rule:
    id: str
    rx: re.Pattern
    keywords: tuple[str, ...]
    entropy: float = 0.0
    secret_group: int = 0
    allows: list[Allow] = field(default_factory=list)


def _compile(rx: str) -> re.Pattern | None:
    for cand in (rx, go_to_py(rx)):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                return re.compile(cand)
        except re.error:
            continue
    return None


def _allow(a: dict) -> Allow:
    rxs = [p for p in (_compile(x) for x in a.get("regexes") or []) if p is not None]
    return Allow(rxs, tuple(w.lower() for w in a.get("stopwords") or []), a.get("regexTarget", "secret"), a.get("condition", "OR"))


_REPORT: dict = {}


def load_rules(path: Path, *, skip_generic: bool = True) -> tuple[list[Rule], list[Allow]]:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    rules, failed = [], []
    for r in data.get("rules", []):
        rid = r.get("id", "")
        if (skip_generic and rid.startswith("generic")) or "regex" not in r:
            continue
        rx = _compile(r["regex"])
        if rx is None:
            failed.append(rid)
            continue
        allows = [_allow(a) for a in r.get("allowlists") or []]
        rules.append(Rule(rid, rx, tuple(k.lower() for k in r.get("keywords") or []), float(r.get("entropy") or 0.0),
                          int(r.get("secretGroup") or 0), allows))
    g = data.get("allowlist") or {}
    glob = [_allow(g)] if (g.get("regexes") or g.get("stopwords")) else []
    _REPORT.update({"rules": len(rules), "failed": failed})
    return rules, glob


def rules_report() -> dict:
    return dict(_REPORT)


def secret_span(rule: Rule, m: re.Match) -> tuple[int, int]:
    if rule.secret_group and m.re.groups >= rule.secret_group and m.group(rule.secret_group):
        return m.span(rule.secret_group)
    if m.re.groups:
        for gi in range(1, m.re.groups + 1):  # gitleaks: 비어 있지 않은 첫 묶음
            if m.group(gi):
                return m.span(gi)
    return m.span(0)


def precise_findings(text: str, rules: list[Rule], glob: list[Allow]) -> list[tuple[str, int, int]]:
    """gitleaks 와 같은 거르기를 건 결과(rule_id, 시작, 끝). 보고와 정책 판단용."""
    low = text.lower()
    out = []
    for r in rules:
        if r.keywords and not any(k in low for k in r.keywords):
            continue
        for m in r.rx.finditer(text):
            s, e = secret_span(r, m)
            sec = text[s:e]
            if r.entropy and shannon_entropy(sec) < r.entropy:
                continue
            ls, le = text.rfind("\n", 0, m.start()) + 1, text.find("\n", m.end())
            line = text[ls: le if le >= 0 else len(text)]
            if any(a.hit(sec, m.group(0), line) for a in r.allows + glob):
                continue
            out.append((r.id, s, e))
    return out
