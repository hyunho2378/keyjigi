"""실시간 감시 상태 저장소(SQLite, WAL).

표 구성:
- connectors     커넥터 상태와 커서(마지막 처리 위치), 연속 실패 수, 다음 폴링 시각
- raw_ledger     수집 원문의 해시 장부(원문 SHA256, 가린 본문, 찾은 비밀값 지문). 원문 평문은 남기지 않는다
- inbox          파이프라인에 넣을 이벤트 대기열(pending → processing → done|failed). 재시작 뒤 이어서 처리
- approvals      승인 대기 행동(실행 에이전트 interrupt 의 thread_id 와 함께). 재시작 뒤에도 남는다
- api_idem       API 멱등 키(같은 키와 같은 본문이면 처음 응답, 다른 본문이면 409)
- audit          감사 로그(해시 사슬: 각 줄이 앞 줄 해시를 품는다)
- profile_versions 프로필 원칙 버전 이력(바꾼 이유와 바뀐 항목)
- stream         SSE 로 내보내는 사건 흐름(id 순서, Last-Event-ID 로 이어 받기)
"""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from ..masking import mask_obj, mask_text
from ..security.logsafe import clean, clean_obj

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS connectors (
  name TEXT PRIMARY KEY, enabled INTEGER, status TEXT, reason TEXT, cursor TEXT DEFAULT '{}',
  last_poll_at TEXT, last_ok_at TEXT, last_error TEXT, last_error_at TEXT, failures INTEGER DEFAULT 0,
  next_poll_at TEXT, polls INTEGER DEFAULT 0, items_total INTEGER DEFAULT 0, last_http_status INTEGER,
  rate_remaining INTEGER, meta TEXT DEFAULT '{}');
CREATE TABLE IF NOT EXISTS raw_ledger (
  id INTEGER PRIMARY KEY AUTOINCREMENT, connector TEXT, item_key TEXT, revision INTEGER, raw_sha256 TEXT,
  fetched_at TEXT, masked_body TEXT, secret_fingerprints TEXT, size INTEGER,
  UNIQUE(connector, raw_sha256));
CREATE TABLE IF NOT EXISTS inbox (
  event_id TEXT PRIMARY KEY, connector TEXT, item_key TEXT, revision INTEGER, at TEXT, source TEXT,
  payload TEXT, content_sha256 TEXT, status TEXT DEFAULT 'pending', attempts INTEGER DEFAULT 0,
  error TEXT, enqueued_at TEXT, processed_at TEXT, seq INTEGER,
  UNIQUE(item_key, revision));
CREATE INDEX IF NOT EXISTS ix_inbox_status ON inbox(status, at, seq);
CREATE TABLE IF NOT EXISTS approvals (
  id TEXT PRIMARY KEY, event_id TEXT, issue_key TEXT, tool TEXT, args TEXT, idempotency_key TEXT,
  thread_id TEXT, status TEXT, created_at TEXT, decided_at TEXT, decided_by TEXT, decision TEXT,
  result TEXT, display TEXT, draft TEXT, evidence TEXT, reason_code TEXT);
CREATE INDEX IF NOT EXISTS ix_approvals_status ON approvals(status, created_at);
CREATE TABLE IF NOT EXISTS api_idem (
  key TEXT PRIMARY KEY, method TEXT, path TEXT, body_sha256 TEXT, status_code INTEGER, response TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, actor TEXT, action TEXT, target TEXT, detail TEXT,
  prev_hash TEXT, hash TEXT);
CREATE TABLE IF NOT EXISTS profile_versions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, profile_id TEXT, version INTEGER, at TEXT, actor TEXT, reason TEXT,
  change TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS stream (
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, type TEXT, data TEXT);
"""


CONNECTOR_COLUMNS = {"enabled", "status", "reason", "cursor", "last_poll_at", "last_ok_at", "last_error", "last_error_at",
                     "failures", "next_poll_at", "polls", "items_total", "last_http_status", "rate_remaining", "meta"}
log = logging.getLogger(__name__)

def utcnow() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def sha256(b: bytes | str) -> str:
    return hashlib.sha256(b.encode() if isinstance(b, str) else b).hexdigest()


class LiveStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.db = sqlite3.connect(str(path), check_same_thread=False, timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(approvals)").fetchall()}
        if "context" not in cols:  # 예전 상태 파일: 원칙 반영에 쓰는 판정 맥락 칸을 덧붙인다
            self.db.execute("ALTER TABLE approvals ADD COLUMN context TEXT")
            self.db.commit()
        self.lock = threading.RLock()
        self.listeners: list = []  # 새 stream 줄을 알릴 콜백(SSE)

    def close(self) -> None:
        with self.lock:
            self.db.close()

    def _x(self, q: str, args=()) -> sqlite3.Cursor:
        with self.lock:
            cur = self.db.execute(q, args)
            self.db.commit()
            return cur

    def _all(self, q: str, args=()) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.db.execute(q, args).fetchall()]

    def _one(self, q: str, args=()) -> dict | None:
        with self.lock:
            r = self.db.execute(q, args).fetchone()
            return dict(r) if r else None

    # ----- 커넥터 -----
    def connector(self, name: str) -> dict:
        row = self._one("SELECT * FROM connectors WHERE name=?", (name,))
        if not row:
            self._x("INSERT OR IGNORE INTO connectors(name, enabled, status) VALUES (?,?,?)", (name, 0, "new"))
            row = self._one("SELECT * FROM connectors WHERE name=?", (name,))
        row["cursor"] = json.loads(row.get("cursor") or "{}")
        row["meta"] = json.loads(row.get("meta") or "{}")
        return row

    def update_connector(self, name: str, **fields) -> None:
        self.connector(name)
        for k in ("cursor", "meta"):
            if k in fields:
                fields[k] = json.dumps(fields[k], ensure_ascii=False)
        if "last_error" in fields and fields["last_error"]:
            fields["last_error"] = mask_text(str(fields["last_error"]))[:500]
        bad = set(fields) - CONNECTOR_COLUMNS
        if bad:  # 칸 이름은 닫힌 목록에서만 온다(SQL 조립에 바깥 글이 들어갈 길이 없다)
            raise ValueError(f"없는 칸: {sorted(bad)}")
        sets = ", ".join(f"{k}=?" for k in sorted(fields))
        self._x(f"UPDATE connectors SET {sets} WHERE name=?", (*(fields[k] for k in sorted(fields)), name))  # nosec B608

    def connectors(self) -> list[dict]:
        rows = self._all("SELECT * FROM connectors ORDER BY name")
        for r in rows:
            r["cursor"] = json.loads(r.get("cursor") or "{}")
            r["meta"] = json.loads(r.get("meta") or "{}")
        return rows

    # ----- 원문 해시 장부 -----
    def add_raw(self, connector: str, item_key: str, revision: int, raw: bytes | str, masked_body: str,
                fingerprints: list[str]) -> tuple[str, bool]:
        """원문 해시와 가린 본문을 남긴다. (해시, 새로 들어왔는지)."""
        h = sha256(raw)
        cur = self._x("INSERT OR IGNORE INTO raw_ledger(connector, item_key, revision, raw_sha256, fetched_at, masked_body,"
                      " secret_fingerprints, size) VALUES (?,?,?,?,?,?,?,?)",
                      (connector, item_key, revision, h, utcnow(), mask_text(masked_body),
                       json.dumps(fingerprints), len(raw)))
        return h, cur.rowcount > 0

    def raw_entries(self, connector: str | None = None, limit: int = 50) -> list[dict]:
        if connector:
            return self._all("SELECT * FROM raw_ledger WHERE connector=? ORDER BY id DESC LIMIT ?", (connector, limit))
        return self._all("SELECT * FROM raw_ledger ORDER BY id DESC LIMIT ?", (limit,))

    # ----- 대기열 -----
    def enqueue(self, ev: dict) -> bool:
        """이벤트를 대기열에 넣는다. 같은 (item_key, revision)은 1번만 들어간다."""
        seq = (self._one("SELECT COALESCE(MAX(seq), 0) AS s FROM inbox") or {"s": 0})["s"] + 1
        cur = self._x("INSERT OR IGNORE INTO inbox(event_id, connector, item_key, revision, at, source, payload, content_sha256,"
                      " enqueued_at, seq) VALUES (?,?,?,?,?,?,?,?,?,?)",
                      (ev["id"], ev["connector"], ev["item_key"], ev["revision"], ev["at"], ev["source"],
                       json.dumps(mask_obj(ev["payload"]), ensure_ascii=False), ev["content_sha256"], utcnow(), seq))
        return cur.rowcount > 0

    def recover_inbox(self) -> int:
        """처리 중에 끊긴 이벤트를 대기로 되돌린다(재시작 복구)."""
        return self._x("UPDATE inbox SET status='pending' WHERE status='processing'").rowcount

    def next_pending(self) -> dict | None:
        with self.lock:
            r = self.db.execute("SELECT * FROM inbox WHERE status='pending' ORDER BY at, seq LIMIT 1").fetchone()
            if not r:
                return None
            self.db.execute("UPDATE inbox SET status='processing', attempts=attempts+1 WHERE event_id=?", (r["event_id"],))
            self.db.commit()
            d = dict(r)
        d["payload"] = json.loads(d["payload"])
        return d

    def finish_inbox(self, event_id: str, ok: bool, error: str = "") -> None:
        self._x("UPDATE inbox SET status=?, error=?, processed_at=? WHERE event_id=?",
                ("done" if ok else "failed", mask_text(error)[:500], utcnow(), event_id))

    def inbox(self, status: str | None = None, limit: int = 100) -> list[dict]:
        q = "SELECT event_id, connector, item_key, revision, at, source, status, attempts, error, processed_at FROM inbox"
        if status:
            return self._all(q + " WHERE status=? ORDER BY at DESC, seq DESC LIMIT ?", (status, limit))
        return self._all(q + " ORDER BY at DESC, seq DESC LIMIT ?", (limit,))

    def inbox_counts(self) -> dict:
        return {r["status"]: r["n"] for r in self._all("SELECT status, COUNT(*) AS n FROM inbox GROUP BY status")}

    # ----- 승인 대기 -----
    def add_approval(self, row: dict) -> None:
        self._x("INSERT OR IGNORE INTO approvals(id, event_id, issue_key, tool, args, idempotency_key, thread_id, status,"
                " created_at, display, draft, evidence, reason_code, context) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (row["id"], row["event_id"], row["issue_key"], row["tool"], json.dumps(row["args"], ensure_ascii=False),
                 row["idempotency_key"], row["thread_id"], "pending", utcnow(),
                 json.dumps(row.get("display") or {}, ensure_ascii=False), mask_text(row.get("draft") or ""),
                 json.dumps(row.get("evidence") or [], ensure_ascii=False), row.get("reason_code", ""),
                 json.dumps(mask_obj(row.get("context") or {}), ensure_ascii=False, default=str)))

    def supersede_pending(self, issue_key: str, keep_id: str) -> list[str]:
        """같은 사안의 앞선 대기 요청을 superseded 로 닫는다(executive-ai-assistant multitask_strategy=rollback)."""
        rows = self._all("SELECT id FROM approvals WHERE issue_key=? AND status='pending' AND id!=?", (issue_key, keep_id))
        for r in rows:
            self._x("UPDATE approvals SET status='superseded', decided_at=?, decided_by='system' WHERE id=?", (utcnow(), r["id"]))
        return [r["id"] for r in rows]

    @staticmethod
    def _approval_view(r: dict) -> dict:
        for k in ("args", "decision", "result", "display", "evidence", "context"):
            if r.get(k):
                r[k] = json.loads(r[k])
        return r

    def approval(self, aid: str) -> dict | None:
        r = self._one("SELECT * FROM approvals WHERE id=?", (aid,))
        return self._approval_view(r) if r else None

    def approvals(self, status: str | None = None, limit: int = 100) -> list[dict]:
        if status:
            rows = self._all("SELECT * FROM approvals WHERE status=? ORDER BY created_at DESC LIMIT ?", (status, limit))
        else:
            rows = self._all("SELECT * FROM approvals ORDER BY created_at DESC LIMIT ?", (limit,))
        return [self._approval_view(r) for r in rows]

    def claim_approval(self, aid: str, actor: str) -> bool:
        """pending 을 deciding 으로 바꾼다. 동시에 두 결정이 오면 1개만 통과한다."""
        return self._x("UPDATE approvals SET status='deciding', decided_by=? WHERE id=? AND status='pending'",
                       (actor, aid)).rowcount == 1

    def release_approval(self, aid: str) -> None:
        self._x("UPDATE approvals SET status='pending' WHERE id=? AND status='deciding'", (aid,))

    def decide_approval(self, aid: str, status: str, decision: dict, result: dict) -> None:
        self._x("UPDATE approvals SET status=?, decided_at=?, decision=?, result=? WHERE id=?",
                (status, utcnow(), json.dumps(mask_obj(decision), ensure_ascii=False),
                 json.dumps(mask_obj(result), ensure_ascii=False, default=str), aid))

    # ----- API 멱등 키 -----
    def idem_get(self, key: str) -> dict | None:
        r = self._one("SELECT * FROM api_idem WHERE key=?", (key,))
        if r:
            r["response"] = json.loads(r["response"])
        return r

    def idem_put(self, key: str, method: str, path: str, body_sha: str, code: int, response) -> None:
        self._x("INSERT OR IGNORE INTO api_idem VALUES (?,?,?,?,?,?,?)",
                (key, method, path, body_sha, code, json.dumps(response, ensure_ascii=False, default=str), utcnow()))

    # ----- 감사 로그(해시 사슬) -----
    def audit(self, actor: str, action: str, target: str, detail: dict | None = None) -> dict:
        with self.lock:
            prev = self.db.execute("SELECT hash FROM audit ORDER BY id DESC LIMIT 1").fetchone()
            prev_h = prev["hash"] if prev else "0" * 64
            at = utcnow()
            actor, action, target = clean(actor, 64), clean(action, 80), clean(target, 300)  # 로그 주입 차단(줄바꿈, ANSI)
            d = json.dumps(clean_obj(mask_obj(detail or {})), ensure_ascii=False, sort_keys=True, default=str)
            h = sha256(f"{prev_h}|{at}|{actor}|{action}|{target}|{d}")
            self.db.execute("INSERT INTO audit(at, actor, action, target, detail, prev_hash, hash) VALUES (?,?,?,?,?,?,?)",
                            (at, actor, action, target, d, prev_h, h))
            self.db.commit()
        self.emit("audit", {"actor": actor, "action": action, "target": target})
        return {"at": at, "hash": h}

    def audit_rows(self, limit: int = 200) -> list[dict]:
        rows = self._all("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,))
        for r in rows:
            r["detail"] = json.loads(r["detail"])
        return rows

    def verify_audit(self) -> dict:
        rows = self._all("SELECT * FROM audit ORDER BY id")
        prev = "0" * 64
        for r in rows:
            h = sha256(f"{prev}|{r['at']}|{r['actor']}|{r['action']}|{r['target']}|{r['detail']}")
            if r["prev_hash"] != prev or r["hash"] != h:
                return {"ok": False, "broken_at": r["id"], "rows": len(rows)}
            prev = r["hash"]
        return {"ok": True, "rows": len(rows), "head": prev}

    # ----- 프로필 버전 -----
    def add_profile_version(self, profile_id: str, actor: str, reason: str, change: dict, data: dict) -> int:
        with self.lock:
            v = self.db.execute("SELECT COALESCE(MAX(version), 0) FROM profile_versions WHERE profile_id=?",
                                (profile_id,)).fetchone()[0] + 1
            self.db.execute("INSERT INTO profile_versions(profile_id, version, at, actor, reason, change, data) VALUES (?,?,?,?,?,?,?)",
                            (profile_id, v, utcnow(), actor, reason, json.dumps(change, ensure_ascii=False),
                             json.dumps(data, ensure_ascii=False)))
            self.db.commit()
            return v

    def profile_versions(self, profile_id: str) -> list[dict]:
        rows = self._all("SELECT id, profile_id, version, at, actor, reason, change FROM profile_versions "
                         "WHERE profile_id=? ORDER BY version DESC", (profile_id,))
        for r in rows:
            r["change"] = json.loads(r["change"])
        return rows

    def profile_version_data(self, profile_id: str, version: int) -> dict | None:
        r = self._one("SELECT data FROM profile_versions WHERE profile_id=? AND version=?", (profile_id, version))
        return json.loads(r["data"]) if r else None

    # ----- 스트림 -----
    def emit(self, typ: str, data: dict) -> int:
        cur = self._x("INSERT INTO stream(at, type, data) VALUES (?,?,?)",
                      (utcnow(), typ, json.dumps(mask_obj(data), ensure_ascii=False, default=str)))
        sid = cur.lastrowid
        for fn in list(self.listeners):
            try:
                fn(sid)
            except Exception as e:  # noqa: BLE001  듣는 쪽 오류가 기록을 막지 않는다
                log.debug("stream listener 오류 %s", type(e).__name__)
        return sid

    def stream_after(self, last_id: int, limit: int = 200) -> list[dict]:
        rows = self._all("SELECT * FROM stream WHERE id>? ORDER BY id LIMIT ?", (last_id, limit))
        for r in rows:
            r["data"] = json.loads(r["data"])
        return rows
