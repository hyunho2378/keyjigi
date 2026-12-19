"""상태 장부(SQLite): 원문 해시, 사실 지문, 사안 상태, 억제 레코드, 판정과 결과, 실행 기록,
학습한 원칙과 변경 이력, 사람 결정 사례."""
from __future__ import annotations

import hashlib
import json
import functools
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
  item_key TEXT, revision INTEGER, event_id TEXT, source TEXT, thread_key TEXT,
  issue_key TEXT, sender TEXT, at TEXT, content_sha256 TEXT, text TEXT, payload TEXT,
  PRIMARY KEY (item_key, revision));
CREATE INDEX IF NOT EXISTS ix_sources_hash ON sources(content_sha256);
CREATE INDEX IF NOT EXISTS ix_sources_issue ON sources(issue_key, at);
CREATE TABLE IF NOT EXISTS facts (
  fact_key TEXT PRIMARY KEY, issue_key TEXT, field TEXT, value TEXT,
  first_event TEXT, first_at TEXT, notified INTEGER DEFAULT 0, notified_event TEXT);
CREATE TABLE IF NOT EXISTS issues (
  issue_key TEXT PRIMARY KEY, status TEXT CHECK (status IN ('open','resolved','suppressed')),
  first_sender TEXT, updated_at TEXT, reason TEXT, last_event TEXT);
CREATE TABLE IF NOT EXISTS suppressions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, scope TEXT, key TEXT, action TEXT,
  created_at TEXT, until TEXT, reopen_if TEXT, source_event TEXT, note TEXT, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS decisions (
  event_id TEXT, at TEXT, issue_key TEXT, stage TEXT, decision TEXT, reason_code TEXT,
  evidence TEXT, draft TEXT, rule_ids TEXT);
CREATE TABLE IF NOT EXISTS executions (
  idempotency_key TEXT PRIMARY KEY, event_id TEXT, tool TEXT, args TEXT, result TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS principles (
  rule_id TEXT PRIMARY KEY, slot TEXT, text TEXT, applies_to TEXT, effect TEXT, exception TEXT, until TEXT,
  source_event TEXT, feedback TEXT, active INTEGER DEFAULT 1, version INTEGER DEFAULT 1,
  created_at TEXT, updated_at TEXT, learned_by TEXT);
CREATE TABLE IF NOT EXISTS principle_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT, rule_id TEXT, event TEXT CHECK (event IN ('ADD','UPDATE','DELETE','REVERT')),
  old TEXT, new TEXT, source_event TEXT, actor TEXT, reason TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS judgment_examples (
  event_id TEXT PRIMARY KEY, at TEXT, source TEXT, provider TEXT, key_id TEXT, project TEXT, reason_code TEXT,
  decision TEXT, tool TEXT, human TEXT, human_reason TEXT, summary TEXT, outcome TEXT);
"""

# 예전 장부 파일에 없는 칸(결정 결과). 열 때 덧붙인다
# 칸 추가는 닫힌 목록의 고정 SQL 문만 쓴다(표와 칸 이름이 바깥 글에서 올 길이 없다)
MIGRATIONS = {
    ("decisions", "outcome"): "ALTER TABLE decisions ADD COLUMN outcome TEXT",
    ("decisions", "human_reason"): "ALTER TABLE decisions ADD COLUMN human_reason TEXT",
}


def fact_key(issue_key: str, field: str, value: str) -> str:
    return f"{issue_key}#{field}#{value}"


def idempotency_key(issue_key: str, action: str, fact_keys: list[str]) -> str:
    h = hashlib.sha256("|".join(sorted(fact_keys)).encode()).hexdigest()[:12]
    return f"{issue_key}:{action}:{h}"


class Ledger:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)  # 도구는 스레드 풀에서 돈다
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        for (table, col), ddl in MIGRATIONS.items():
            cols = {r[0] for r in self.db.execute("SELECT name FROM pragma_table_info(?)", (table,)).fetchall()}
            if col not in cols:
                self.db.execute(ddl)
        self.db.commit()

    # ----- 원문 -----
    def has_hash(self, sha: str) -> dict | None:
        r = self.db.execute("SELECT event_id, item_key, revision FROM sources WHERE content_sha256=?", (sha,)).fetchone()
        return dict(r) if r else None

    def has_revision(self, item_key: str, revision: int) -> bool:
        return self.db.execute("SELECT 1 FROM sources WHERE item_key=? AND revision=?", (item_key, revision)).fetchone() is not None

    def add_source(self, ev, issue_key: str, sender: str, text: str) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO sources VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (ev.item_key, ev.revision, ev.id, ev.source, ev.thread_key, issue_key, sender,
             ev.at.isoformat(), ev.content_sha256, text, json.dumps(ev.payload, ensure_ascii=False)))
        self.db.commit()

    def sources_for(self, *, item_key: str = "", issue_key: str = "", as_of: datetime, window_h: int = 72) -> list[dict]:
        lo = (as_of - timedelta(hours=window_h)).isoformat()
        if item_key:
            q = "SELECT * FROM sources WHERE item_key=? AND at<=? ORDER BY at, revision"
            rows = self.db.execute(q, (item_key, as_of.isoformat())).fetchall()
        else:
            q = "SELECT * FROM sources WHERE issue_key=? AND at<=? AND at>=? ORDER BY at, revision"
            rows = self.db.execute(q, (issue_key, as_of.isoformat(), lo)).fetchall()
        return [dict(r) for r in rows]

    def sources_by_source(self, source: str, *, as_of: datetime, limit: int = 20) -> list[dict]:
        """같은 source 의 최근 원문(예: 이전 비용 스냅샷 기준선, 작업 일정). 도메인 읽기 도구용."""
        rows = self.db.execute("SELECT * FROM sources WHERE source=? AND at<=? ORDER BY at DESC LIMIT ?",
                               (source, as_of.isoformat(), limit)).fetchall()
        return [dict(r) for r in rows]

    # ----- 사실 -----
    def known_values(self, issue_key: str, exclude_event: str = "") -> dict[str, str]:
        """사안의 필드별 가장 최근 값(이번 이벤트 제외)."""
        rows = self.db.execute(
            "SELECT field, value FROM facts WHERE issue_key=? AND first_event!=? ORDER BY first_at",
            (issue_key, exclude_event)).fetchall()
        return {r["field"]: r["value"] for r in rows}

    def add_facts(self, issue_key: str, facts: dict[str, str], ev) -> list[str]:
        keys = []
        for f, v in facts.items():
            k = fact_key(issue_key, f, v)
            keys.append(k)
            self.db.execute("INSERT OR IGNORE INTO facts(fact_key, issue_key, field, value, first_event, first_at) VALUES (?,?,?,?,?,?)",
                            (k, issue_key, f, v, ev.id, ev.at.isoformat()))
        self.db.commit()
        return keys

    def notified(self, keys: list[str]) -> list[str]:
        if not keys:
            return []
        # 키 목록은 JSON 값 1개로 넘긴다(자리표시 개수를 SQL 글에 조립하지 않는다)
        q = "SELECT fact_key FROM facts WHERE notified=1 AND fact_key IN (SELECT value FROM json_each(?))"
        return [r[0] for r in self.db.execute(q, (json.dumps(list(keys)),)).fetchall()]

    def mark_notified(self, keys: list[str], event_id: str) -> None:
        for k in keys:
            self.db.execute("UPDATE facts SET notified=1, notified_event=? WHERE fact_key=?", (event_id, k))
        self.db.commit()

    # ----- 사안 -----
    def issue(self, issue_key: str) -> dict | None:
        r = self.db.execute("SELECT * FROM issues WHERE issue_key=?", (issue_key,)).fetchone()
        return dict(r) if r else None

    def ensure_issue(self, issue_key: str, sender: str, ev) -> dict:
        if not self.issue(issue_key):
            self.db.execute("INSERT INTO issues VALUES (?,?,?,?,?,?)",
                            (issue_key, "open", sender, ev.at.isoformat(), "created", ev.id))
            self.db.commit()
        return self.issue(issue_key)

    def set_status(self, issue_key: str, status: str, reason: str, ev) -> None:
        self.db.execute("UPDATE issues SET status=?, reason=?, updated_at=?, last_event=? WHERE issue_key=?",
                        (status, reason, ev.at.isoformat(), ev.id, issue_key))
        self.db.commit()

    # ----- 억제 -----
    def add_suppression(self, *, scope: str, key: str, action: str, now: datetime, days: int,
                        reopen_if: list[str], source_event: str, note: str) -> dict:
        until = (now + timedelta(days=days)).isoformat()
        self.db.execute(
            "INSERT INTO suppressions(scope, key, action, created_at, until, reopen_if, source_event, note) VALUES (?,?,?,?,?,?,?,?)",
            (scope, key, action, now.isoformat(), until, json.dumps(reopen_if), source_event, note))
        self.db.commit()
        return {"scope": scope, "key": key, "action": action, "until": until, "reopen_if": reopen_if, "note": note}

    def active_suppressions(self, issue_key: str, now: datetime) -> list[dict]:
        rows = self.db.execute("SELECT * FROM suppressions WHERE active=1 AND scope='issue' AND key=? AND until>?",
                               (issue_key, now.isoformat())).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["reopen_if"] = json.loads(d["reopen_if"])
            out.append(d)
        return out

    def deactivate_suppressions(self, issue_key: str) -> None:
        self.db.execute("UPDATE suppressions SET active=0 WHERE key=?", (issue_key,))
        self.db.commit()

    # ----- 판정과 실행 -----
    def add_decision(self, ev, issue_key: str, stage: str, final: dict, rule_ids: list[str]) -> None:
        self.db.execute("INSERT INTO decisions(event_id, at, issue_key, stage, decision, reason_code, evidence, draft, rule_ids)"
                        " VALUES (?,?,?,?,?,?,?,?,?)",
                        (ev.id, ev.at.isoformat(), issue_key, stage, final["decision"], final["reason_code"],
                         json.dumps(final.get("evidence_quotes", []), ensure_ascii=False), final.get("draft") or "",
                         json.dumps(rule_ids)))
        self.db.commit()

    def record_outcome(self, event_id: str, outcome: str, human_reason: str = "") -> None:
        """결정 결과(승인 후 실행, 수정 후 실행, 거절 후 억제)와 사람의 이유를 판정 줄에 채운다(agno record_outcome)."""
        self.db.execute("UPDATE decisions SET outcome=?, human_reason=? WHERE event_id=?", (outcome, human_reason, event_id))
        self.db.commit()

    def recent_decisions(self, issue_key: str, limit: int = 5) -> list[dict]:
        rows = self.db.execute("SELECT event_id, at, decision, reason_code, outcome, human_reason FROM decisions"
                               " WHERE issue_key=? ORDER BY at DESC LIMIT ?", (issue_key, limit)).fetchall()
        return [{k: v for k, v in dict(r).items() if v not in (None, "")} for r in rows]

    def execution(self, key: str) -> dict | None:
        r = self.db.execute("SELECT * FROM executions WHERE idempotency_key=?", (key,)).fetchone()
        return dict(r) if r else None

    def add_execution(self, key: str, event_id: str, tool: str, args: dict, result: str, at: datetime) -> None:
        self.db.execute("INSERT INTO executions VALUES (?,?,?,?,?,?)",
                        (key, event_id, tool, json.dumps(args, ensure_ascii=False), result, at.isoformat()))
        self.db.commit()

    def forget_event(self, event_id: str) -> None:
        """처리 도중 실패한 이벤트의 기록을 지운다(다시 처리할 때 재수집 중복으로 오판하지 않게)."""
        for q in ("DELETE FROM sources WHERE event_id=?", "DELETE FROM facts WHERE first_event=?",
                  "DELETE FROM decisions WHERE event_id=?", "DELETE FROM judgment_examples WHERE event_id=?"):
            self.db.execute(q, (event_id,))
        self.db.commit()

    def snapshot(self, issue_key: str, now: datetime, exclude_event: str = "") -> dict:
        """판단 단계 읽기 도구(ledger_lookup)가 돌려주는 내용."""
        iss = self.issue(issue_key)
        facts = self.db.execute("SELECT field, value, first_event, notified FROM facts WHERE issue_key=? AND first_event!=? ORDER BY first_at",
                                (issue_key, exclude_event)).fetchall()
        return {
            "issue_key": issue_key,
            "status": iss["status"] if iss else "new",
            "status_reason": iss["reason"] if iss else "",
            "known_facts": [dict(f) for f in facts],
            "active_suppressions": [{k: s[k] for k in ("action", "until", "reopen_if", "note")} for s in self.active_suppressions(issue_key, now)],
            "recent_decisions": self.recent_decisions(issue_key),
        }


# 도구 호출이 여러 스레드에서 동시에 오므로 모든 공개 메서드를 한 잠금으로 묶는다
_LOCK = threading.RLock()


def _locked(fn):
    @functools.wraps(fn)
    def inner(*a, **k):
        with _LOCK:
            return fn(*a, **k)
    return inner


for _n, _f in list(vars(Ledger).items()):
    if callable(_f) and not _n.startswith("__"):
        setattr(Ledger, _n, _locked(_f))
