"""감시 루프(agent-core watch): 커넥터를 주기적으로 폴링하고 같은 파이프라인에 이벤트로 넣는다.

처리 순서(1회전):
1. 커넥터 상태 확인(켜짐, 꺼짐과 이유)
2. 키 목록(live.yaml inventory)이 바뀌었으면 key_inventory 맥락 원문을 넣는다
3. 주기가 된 커넥터마다 poll → 원문 해시 장부 → 정규화(비밀값은 지문으로) → 대기열
   커서는 대기열에 넣은 뒤에만 저장한다(끊겨도 원문을 잃지 않는다. 같은 항목과 리비전은 대기열이 1번만 받는다)
4. 대기열을 시각 순서로 처리한다(사전 차단 → 규칙 → 판단 → 검증 → 사건 처리 → 승인 대기)

실패 복구: 재시작하면 처리 중이던 대기열 항목을 대기로 되돌리고 이어서 처리한다. 커넥터 오류는 연속 실패 수에 따라
지수 백오프로 다음 폴링을 미룬다. 권한 없음과 기능 꺼짐은 상태로 표시하고 정해진 주기에 다시 본다.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from datetime import datetime, timedelta

from ..connectors.gemini_usage import GeminiUsage
from ..masking import mask_text
from ..security.llm_guard import injection_signals, obj_text
from .connectors.base import Connector, ConnectorUnavailable, RawItem
from .connectors.calendar_ics import CalendarICS
from .connectors.deprecations import Deprecations
from .connectors.git_commits import GitCommits
from .connectors.github_secret_scanning import GitHubSecretScanning
from .connectors.usage import AnthropicUsage, OpenAIUsage
from .runtime import LiveRunner, normalize, now_kst
from .store import LiveStore

REGISTRY = {c.name: c for c in (GitHubSecretScanning, GitCommits, OpenAIUsage, AnthropicUsage, GeminiUsage, Deprecations,
                                        CalendarICS)}
MAX_ATTEMPTS = 3


def build_connectors(cfg: dict) -> list[Connector]:
    inv = cfg.get("inventory") or {}
    repo_status = {r["repo"]: r.get("status", "active") for r in inv.get("repos") or []}
    out = []
    for name, cls in REGISTRY.items():
        c_cfg = (cfg.get("connectors") or {}).get(name) or {"enabled": False}
        out.append(cls(c_cfg, repo_status=repo_status) if cls is Deprecations else cls(c_cfg))
    return out


class Watcher:
    def __init__(self, cfg: dict, store: LiveStore, runner: LiveRunner, connectors: list[Connector] | None = None):
        self.cfg, self.store, self.runner = cfg, store, runner
        self.connectors = connectors if connectors is not None else build_connectors(cfg)
        self.by_name = {c.name: c for c in self.connectors}
        self.stop_event = threading.Event()
        self.drain_lock = threading.Lock()
        self.base_backoff_s = float(cfg.get("backoff_base_s", 30))

    # ----- 상태 -----
    def sync_status(self) -> list[dict]:
        out = []
        for c in self.connectors:
            ok, why = c.enabled()
            st = self.store.connector(c.name)
            fields = {"enabled": int(ok), "reason": why}
            if not ok:
                fields["status"] = "disabled"
            elif st["status"] in ("new", "disabled"):
                fields["status"] = "idle"
            self.store.update_connector(c.name, **fields)
            out.append({"name": c.name, "enabled": ok, "reason": why})
        return out

    def status(self) -> list[dict]:
        rows = self.store.connectors()
        for r in rows:
            c = self.by_name.get(r["name"])
            r["interval_s"] = c.interval_s if c else None
            r["cursor_keys"] = list((r.pop("cursor") or {}).keys())  # 커서 값(ETag 등)은 내보내지 않는다
        return rows

    # ----- 키 목록 맥락 -----
    def sync_inventory(self) -> bool:
        inv = self.cfg.get("inventory")
        if not inv:
            return False
        body = json.dumps(inv, sort_keys=True, ensure_ascii=False)
        st = self.store.connector("inventory")
        h = hashlib.sha256(body.encode()).hexdigest()
        if st["cursor"].get("sha256") == h:
            return False
        rev = int(st["cursor"].get("revision", 0)) + 1
        item = RawItem(item_key="inventory:live.yaml", revision=rev, at=now_kst().isoformat(), source="key_inventory",
                       payload={"keys": inv.get("keys") or [], "repos": inv.get("repos") or []}, raw=body, masked_body=body)
        self.ingest("inventory", [item])
        self.store.update_connector("inventory", enabled=1, status="ok", cursor={"sha256": h, "revision": rev},
                                    last_ok_at=now_kst().isoformat(), reason="live.yaml inventory")
        return True

    # ----- 수집 -----
    def ingest(self, connector: str, items: list[RawItem]) -> dict:
        new_raw = queued = 0
        for it in items:
            _, is_new = self.store.add_raw(connector, it.item_key, it.revision, it.raw or json.dumps(it.payload),
                                           it.masked_body or json.dumps(it.payload, ensure_ascii=False), it.secrets)
            new_raw += int(is_new)
            if it.source.startswith("_"):
                continue  # 장부에만 남기는 원문(예: 폐기 공지 페이지 전체)
            ev = normalize(it, self.runner.adapter, connector)
            signals = injection_signals(obj_text(ev["payload"]))
            if signals:  # 원문 속 지시는 따르지 않고 기록만 한다(판정은 규칙 R1, 행동은 정책 엔진이 막는다)
                self.store.audit("system", "input.injection_signal", it.item_key[:120], {"connector": connector, "signals": signals})
            queued += int(self.store.enqueue(ev))
        return {"raw_new": new_raw, "queued": queued}

    def due(self, name: str) -> bool:
        st = self.store.connector(name)
        nxt = st.get("next_poll_at")
        return not nxt or datetime.fromisoformat(nxt) <= now_kst()

    def poll(self, c: Connector, force: bool = False) -> dict:
        ok, why = c.enabled()
        if not ok:
            self.store.update_connector(c.name, enabled=0, status="disabled", reason=why)
            return {"name": c.name, "status": "disabled", "reason": why}
        if not force and not self.due(c.name):
            return {"name": c.name, "status": "not_due"}
        st = self.store.connector(c.name)
        t0 = now_kst()
        self.store.update_connector(c.name, enabled=1, status="polling", last_poll_at=t0.isoformat())
        try:
            res = c.poll(st["cursor"])
        except ConnectorUnavailable as e:
            self.store.update_connector(c.name, status=e.status, reason=e.reason, last_http_status=e.http_status,
                                        last_error=e.reason, last_error_at=t0.isoformat(), polls=st["polls"] + 1,
                                        next_poll_at=(t0 + timedelta(seconds=c.interval_s)).isoformat())
            self.store.emit("source_status", {"name": c.name, "status": e.status, "reason": e.reason, "http_status": e.http_status})
            return {"name": c.name, "status": e.status, "reason": e.reason, "http_status": e.http_status}
        except Exception as e:  # noqa: BLE001  일시 오류: 지수 백오프
            fails = int(st["failures"] or 0) + 1
            wait = min(c.interval_s, self.base_backoff_s * (2 ** (fails - 1)))
            msg = mask_text(f"{type(e).__name__}: {e}")[:300]
            self.store.update_connector(c.name, status="error", failures=fails, last_error=msg, last_error_at=t0.isoformat(),
                                        polls=st["polls"] + 1, next_poll_at=(t0 + timedelta(seconds=wait)).isoformat())
            self.store.emit("source_status", {"name": c.name, "status": "error", "error": msg, "retry_in_s": wait})
            return {"name": c.name, "status": "error", "error": msg, "retry_in_s": wait}
        counts = self.ingest(c.name, res.items)
        self.store.update_connector(
            c.name, status="ok", reason=res.note, cursor=res.cursor, failures=0, last_ok_at=now_kst().isoformat(),
            polls=st["polls"] + 1, items_total=st["items_total"] + counts["queued"], last_http_status=res.http_status,
            rate_remaining=res.rate_remaining, meta=res.meta,
            next_poll_at=(now_kst() + timedelta(seconds=c.interval_s)).isoformat())
        out = {"name": c.name, "status": "ok", "note": res.note, "items": len(res.items), **counts,
               "http_status": res.http_status}
        self.store.emit("source_polled", out)
        return out

    def drain(self, limit: int = 1000) -> list[dict]:
        """대기열을 처리한다. 실패한 항목은 MAX_ATTEMPTS 번까지 다시 시도한다."""
        done = []
        with self.drain_lock:
            for _ in range(limit):
                row = self.store.next_pending()
                if not row:
                    break
                try:
                    rec = self.runner.process_row(row)
                    self.store.finish_inbox(row["event_id"], True)
                    done.append({"event_id": row["event_id"], "decision": rec["final"]["decision"],
                                 "reason_code": rec["final"]["reason_code"], "source": row["source"]})
                except Exception as e:  # noqa: BLE001
                    err = f"{type(e).__name__}: {e}"
                    if int(row["attempts"]) + 1 >= MAX_ATTEMPTS:
                        self.store.finish_inbox(row["event_id"], False, err)
                    else:
                        self.store.finish_inbox(row["event_id"], False, err)
                        self.store._x("UPDATE inbox SET status='pending' WHERE event_id=?", (row["event_id"],))
                    self.store.emit("event_failed", {"event_id": row["event_id"], "error": mask_text(err)[:300]})
                    done.append({"event_id": row["event_id"], "error": mask_text(err)[:300]})
        return done

    def run_once(self, force: bool = True, only: list[str] | None = None) -> dict:
        self.sync_status()
        self.sync_inventory()
        polls = [self.poll(c, force=force) for c in self.connectors if not only or c.name in only]
        processed = self.drain()
        return {"polls": polls, "processed": processed}

    def start(self) -> int:
        recovered = self.store.recover_inbox()
        self.store.audit("system", "watch.start", "watcher", {"recovered_inbox": recovered})
        return recovered

    def run_forever(self, tick_s: float = 5.0) -> None:
        self.start()
        while not self.stop_event.is_set():
            try:
                self.run_once(force=False)
            except Exception as e:  # noqa: BLE001
                self.store.emit("watch_error", {"error": mask_text(str(e))[:300]})
            self.stop_event.wait(tick_s)
        self.store.audit("system", "watch.stop", "watcher", {})


def run_in_thread(w: Watcher, tick_s: float = 5.0) -> threading.Thread:
    t = threading.Thread(target=w.run_forever, args=(tick_s,), daemon=True, name="keyjigi-watch")
    t.start()
    return t


def wait_drained(store: LiveStore, timeout_s: float = 60) -> bool:
    end = time.time() + timeout_s
    while time.time() < end:
        c = store.inbox_counts()
        if not c.get("pending") and not c.get("processing"):
            return True
        time.sleep(0.2)
    return False
