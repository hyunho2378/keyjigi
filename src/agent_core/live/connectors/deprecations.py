"""모델 폐기 공지 페이지 수집기(공개 페이지 HTML 파싱, 캐시, 변경 감지).

- 조건부 요청(ETag, Last-Modified)으로 바뀌지 않은 페이지는 받지 않는다.
- 받은 페이지의 표에서 (모델, 종료일, 대체 모델, 공지일)을 뽑아 행 해시를 커서에 둔다. 새 행과 바뀐 행만 다룬다.
- 새 행의 모델 이름을 감시 저장소 파일에서 찾아(코드, 주석, 문서 구분) 저장소마다 deprecation_notice 원문을 만든다.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path

from ...domain_loader import ROOT
from ..http import HttpClient
from .base import Connector, ConnectorUnavailable, PollResult, RawItem

KST = timezone(timedelta(hours=9))
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
CODE_EXT = {".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".go", ".rb", ".java", ".kt", ".swift", ".rs",
            ".yaml", ".yml", ".toml", ".json", ".env", ".sh"}
DOC_EXT = {".md", ".mdx", ".txt", ".rst", ".html"}
SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__", "out", "dist", ".runs", "var", "build", ".next"}


class _Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[str]]] = []
        self._cell: list[str] | None = None
        self._row: list[str] | None = None
        self._depth = 0

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._depth += 1
            self.tables.append([])
        elif tag == "tr" and self._depth:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(re.sub(r"\s+", " ", "".join(self._cell)).strip())
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if self._row and self.tables:
                self.tables[-1].append(self._row)
            self._row = None
        elif tag == "table" and self._depth:
            self._depth -= 1

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def parse_date(s: str) -> tuple[str | None, bool]:
    """'Jan 6, 2027', 'January 22, 2027', '2027-01-14', 'Not sooner than November 9, 2027' → (YYYY-MM-DD, 잠정 여부)."""
    if not s:
        return None, False
    tentative = bool(re.search(r"not sooner|tentative|tbd|no sooner", s, re.I))
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return m.group(0), tentative
    m = re.search(r"([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})", s)
    if m and m.group(1)[:3].lower() in MONTHS:
        return f"{int(m.group(3)):04d}-{MONTHS[m.group(1)[:3].lower()]:02d}-{int(m.group(2)):02d}", tentative
    return None, tentative


def _col(header: list[str], *needles: str) -> int | None:
    for i, h in enumerate(header):
        hl = h.lower()
        if any(n in hl for n in needles):
            return i
    return None


MODEL_ID = re.compile(r"\b((?:gpt|o\d|claude|gemini|text-|tts|whisper|dall-e|chatgpt|davinci|babbage|computer-use|codex|omni)"
                      r"[a-z0-9.\-:]*)", re.I)


def parse_page(html: str, provider: str, url: str) -> list[dict]:
    """페이지의 폐기 표 행을 뽑는다. 모델 열과 날짜 열이 있는 표만 본다."""
    p = _Tables()
    p.feed(html)
    rows = []
    for t in p.tables:
        if len(t) < 2:
            continue
        hdr = t[0]
        mi = _col(hdr, "model")
        di = _col(hdr, "shutdown", "retirement", "retire", "sunset")
        if mi is None or di is None:
            continue
        ri = _col(hdr, "replacement")
        ni = _col(hdr, "notice", "deprecat", "announce")
        si = _col(hdr, "state", "status")
        for r in t[1:]:
            if len(r) <= max(mi, di):
                continue
            if si is not None and si < len(r) and r[si].strip().lower() == "active":
                continue  # 아직 폐기 공지가 없는 모델
            retire, tentative = parse_date(r[di])
            if not retire:
                continue
            notice = parse_date(r[ni])[0] if ni is not None and ni < len(r) and ni != di else None
            repl = r[ri] if ri is not None and ri < len(r) else ""
            for model in {m.group(1).rstrip(".,:").lower() for m in MODEL_ID.finditer(r[mi])}:
                if len(model) < 4:
                    continue
                rows.append({"provider": provider, "model": model, "retire_at": retire, "tentative": tentative,
                             "announced_at": notice or "", "replacement": repl[:120], "url": url})
    uniq = {}
    for r in rows:
        uniq[(r["model"], r["retire_at"])] = r
    return sorted(uniq.values(), key=lambda r: (r["retire_at"], r["model"]))


def row_hash(r: dict) -> str:
    return hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest()[:16]


def _model_alias(model: str) -> list[str]:
    """claude-opus-4-5-20251101 → claude-opus-4-5 도 찾는다(날짜 꼬리표 없는 별칭)."""
    out = [model]
    m = re.match(r"(.+)-\d{8}$", model)
    if m:
        out.append(m.group(1))
    return out


def repo_index(root: Path, exclude: list[str] | None = None) -> list[tuple[str, str, list[str]]]:
    """저장소 파일을 1번만 읽어 둔다(모델마다 다시 읽지 않는다). [(상대 경로, 확장자, 줄 목록)]."""
    out = []
    exclude = exclude or []
    for f in sorted(root.rglob("*")):
        rel = f.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts) or any(str(rel).startswith(e) for e in exclude):
            continue
        if not f.is_file() or f.suffix.lower() not in CODE_EXT | DOC_EXT or f.stat().st_size > 500_000:
            continue
        try:
            out.append((str(rel), f.suffix.lower(), f.read_text(encoding="utf-8").splitlines()))
        except (UnicodeDecodeError, OSError):
            continue
    return out


def find_usage(root: Path, model: str, limit: int = 30, exclude: list[str] | None = None,
               index: list | None = None) -> list[dict]:
    # 앞뒤가 이름 글자면 다른 모델이다(gpt-4o 와 gpt-4o-mini, gpt-5 와 gpt-5.4)
    rx = re.compile(r"(?<![A-Za-z0-9.\-])(" + "|".join(re.escape(a) for a in _model_alias(model)) + r")(?![A-Za-z0-9\-]|\.\d)")
    out = []
    for rel, suffix, lines in (index if index is not None else repo_index(root, exclude)):
        for i, l in enumerate(lines, 1):
            if rx.search(l):
                s = l.strip()
                kind = "doc" if suffix in DOC_EXT else (
                    "comment" if s.startswith(("//", "#", "/*", "*", "--")) else "code")
                out.append({"path": rel, "line": i, "kind": kind, "text": s[:200]})
                if len(out) >= limit:
                    return out
    return out


class Deprecations(Connector):
    name = "deprecations"
    interval_s = 21600

    def __init__(self, cfg: dict | None = None, http: HttpClient | None = None, repo_status: dict | None = None):
        super().__init__(cfg)
        self.pages = list(self.cfg.get("pages") or [])
        self.http = http or HttpClient(self.name, rate_per_min=float(self.cfg.get("rate_per_min", 6)))
        self.repos = []
        for r in self.cfg.get("scan_repos") or []:
            p = Path(r["path"]).expanduser()
            self.repos.append({**r, "path": p if p.is_absolute() else (ROOT / p).resolve()})
        self.repo_status = repo_status or {}

    def enabled(self) -> tuple[bool, str]:
        ok, why = super().enabled()
        if ok and not self.pages:
            return False, "수집할 페이지가 없음"
        return ok, why

    def poll(self, cursor: dict) -> PollResult:
        cursor = json.loads(json.dumps(cursor or {}))
        items: list[RawItem] = []
        notes, status, meta = [], None, {"pages": {}}
        now = datetime.now(KST).isoformat(timespec="seconds")
        for pg in self.pages:
            prov, url = pg["provider"], pg["url"]
            cur = cursor.setdefault(prov, {"etag": None, "last_modified": None, "body_sha": None, "rows": {}})
            r = self.http.get(url, etag=cur.get("etag"), last_modified=cur.get("last_modified"))
            status = r.status
            if r.status == 304:
                meta["pages"][prov] = {"status": 304, "changed": False}
                notes.append(f"{prov}: 바뀐 것 없음(304)")
                continue
            if r.status != 200:
                if r.status in (401, 403, 404):
                    raise ConnectorUnavailable("unavailable", f"{prov}: HTTP {r.status}", r.status)
                raise RuntimeError(f"{prov}: HTTP {r.status}")
            body = r.text()
            sha = hashlib.sha256(r.body).hexdigest()
            cur["etag"], cur["last_modified"] = r.header("ETag") or None, r.header("Last-Modified") or None
            rows = parse_page(body, prov, url)
            changed_rows = [x for x in rows if cur["rows"].get(f"{x['model']}") != row_hash(x)]
            meta["pages"][prov] = {"status": 200, "bytes": len(r.body), "rows": len(rows), "new_or_changed": len(changed_rows),
                                   "body_changed": sha != cur.get("body_sha")}
            cur["body_sha"] = sha
            table_text = "\n".join(f"{x['model']} | {x['retire_at']} | {x['replacement']} | {x['announced_at']}" for x in rows)
            items.append(RawItem(item_key=f"deprecation-page:{prov}", revision=0, at=now, source="_page",
                                 payload={"provider": prov, "url": url, "rows": len(rows)}, raw=r.body,
                                 masked_body=table_text))
            matched = 0
            indexes = {r["name"]: repo_index(r["path"], r.get("exclude")) for r in self.repos} if changed_rows else {}
            for x in changed_rows:
                cur["rows"][x["model"]] = row_hash(x)
                for repo in self.repos:
                    hits = find_usage(repo["path"], x["model"], index=indexes[repo["name"]])
                    if not hits:
                        continue
                    matched += 1
                    payload = {**{k: x[k] for k in ("provider", "model", "retire_at", "replacement", "url")},
                               "announced_at": x["announced_at"] or "-", "repo": repo["name"],
                               "repo_status": self.repo_status.get(repo["name"], "active"), "matches": hits,
                               "error_log": [], "tentative": x["tentative"], "origin": "deprecation_page"}
                    items.append(RawItem(item_key=f"deprecation:{prov}:{x['model']}:{repo['name']}", revision=1, at=now,
                                         source="deprecation_notice", payload=payload,
                                         raw=json.dumps(payload, sort_keys=True, ensure_ascii=False),
                                         masked_body=json.dumps(payload, ensure_ascii=False)))
            notes.append(f"{prov}: 표 {len(rows)}행, 새로 바뀐 행 {len(changed_rows)}, 저장소 일치 {matched}")
        return PollResult(items=items, cursor=cursor, http_status=status, note="; ".join(notes), meta=meta)
