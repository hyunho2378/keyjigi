"""보안 상태 저장소(state_dir/security.sqlite, 권한 0600).

- key_checks: 키 생존 검증 기록(이름표, 상태, HTTP 코드, 이유, 시각). 값과 응답 본문은 넣지 않는다
- revocations: 폐기 추적(요청 수락과 실제 죽음 확인을 따로 적는다)
- nonces: 웹훅 재전송 방지 nonce(만료 시각이 지난 줄은 지운다)
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS key_checks(id INTEGER PRIMARY KEY, label TEXT, provider TEXT, state TEXT, http_status INTEGER,
  reason TEXT, purpose TEXT, at REAL);
CREATE TABLE IF NOT EXISTS revocations(label TEXT PRIMARY KEY, provider TEXT, stage TEXT, requested_at REAL,
  provider_status INTEGER, accepted INTEGER, confirmed_at REAL, checks TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS nonces(nonce TEXT PRIMARY KEY, expires_at REAL);
"""


class SecurityDB:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        os.close(fd)
        os.chmod(self.path, 0o600)
        self.db = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock:
            self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    # ----- nonce -----
    def nonce_seen_or_add(self, nonce: str, ttl_s: float, now: float | None = None) -> bool:
        """처음 보는 nonce 면 저장하고 False, 이미 있으면 True(재전송)."""
        now = now or time.time()
        with self.lock:
            self.db.execute("DELETE FROM nonces WHERE expires_at < ?", (now,))
            try:
                self.db.execute("INSERT INTO nonces(nonce, expires_at) VALUES(?, ?)", (nonce, now + ttl_s))
                return False
            except sqlite3.IntegrityError:
                return True

    # ----- 키 검증 기록 -----
    def add_check(self, label: str, provider: str, state: str, http_status: int | None, reason: str, purpose: str) -> None:
        with self.lock:
            self.db.execute("INSERT INTO key_checks(label, provider, state, http_status, reason, purpose, at) VALUES(?,?,?,?,?,?,?)",
                            (label, provider, state, http_status, reason[:200], purpose, time.time()))

    def checks(self, label: str | None = None, limit: int = 50) -> list[dict]:
        if label:
            rows = self.db.execute("SELECT * FROM key_checks WHERE label=? ORDER BY id DESC LIMIT ?", (label, limit))
        else:
            rows = self.db.execute("SELECT * FROM key_checks ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(r) for r in rows]

    # ----- 폐기 추적 -----
    def revocation(self, label: str) -> dict | None:
        r = self.db.execute("SELECT * FROM revocations WHERE label=?", (label,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["checks"] = json.loads(d["checks"] or "[]")
        return d

    def put_revocation(self, d: dict) -> None:
        with self.lock:
            self.db.execute(
                "INSERT OR REPLACE INTO revocations(label, provider, stage, requested_at, provider_status, accepted, confirmed_at,"
                " checks, note) VALUES(?,?,?,?,?,?,?,?,?)",
                (d["label"], d["provider"], d["stage"], d.get("requested_at"), d.get("provider_status"), int(bool(d.get("accepted"))),
                 d.get("confirmed_at"), json.dumps(d.get("checks") or []), d.get("note", "")[:300]))
