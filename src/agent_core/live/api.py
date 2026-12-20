"""키지기 실시간 백엔드 API(FastAPI). 127.0.0.1 에서만 뜨고 토큰 인증을 쓴다.

인증: `Authorization: Bearer <토큰>`(상수시간 비교, 연속 실패 잠금). EventSource 는 머리글을 못 붙이므로 SSE 는
`POST /v1/stream/ticket` 으로 받은 60초 1회용 표(`?ticket=`)를 쓴다. 긴 수명 토큰은 주소(`?token=`)로 받지 않는다.
토큰은 KEYJIGI_API_TOKEN 또는 상태 폴더의 api_token 파일(0600). `POST /v1/security/token/rotate` 나
`python -m agent_core.security rotate-token` 으로 바꾼다.
방어 계층(security.http_guard.SecurityMiddleware): 루프백 클라이언트, Host(DNS 리바인딩), Origin 과 Sec-Fetch-Site(CSRF),
JSON 전용 쓰기, 속도 제한, 본문 크기, 보안 헤더, 응답 DLP.
웹훅(POST /v1/events)은 토큰 대신 HMAC-SHA256 서명을 쓴다: X-Keyjigi-Timestamp, X-Keyjigi-Signature: sha256=<hex>
서명 대상은 `<timestamp>.<본문 바이트>` 이고 시각은 5분 안이어야 한다. 서명 값은 nonce 저장소에 남아 같은 요청의
재전송은 다시 처리하지 않고 `replayed: true` 중복 응답을 받는다.
상태를 바꾸는 POST 는 Idempotency-Key 머리글을 받는다. 같은 키와 같은 본문이면 처음 응답을 그대로, 다른 본문이면 409.
"""
from __future__ import annotations

import asyncio
import hmac
import json
import secrets
import threading
from pathlib import Path

import yaml
from fastapi import Body, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from ..masking import mask_obj
from ..security.envaudit import audit_env, audit_files
from ..security.http_guard import SIG_WINDOW_S, SecurityMiddleware, StreamTickets, TokenManager, secret_file
from ..security.http_guard import sign as sign  # noqa: PLC0414  시험과 앱이 쓰는 이름을 그대로 내보낸다
from ..security.http_guard import verify_signature
from ..security.liveness import LivenessChecker, result_dict
from ..security.llm_guard import injection_signals, isolate_obj, obj_text
from ..security.logsafe import has_control
from ..security.state import SecurityDB
from ..security.vault import Vault, VaultError
from .connectors.base import RawItem
from .runtime import ApprovalNotFound, LiveRunner, now_kst
from .store import LiveStore, sha256
from .watcher import Watcher

LOOPBACK = {"127.0.0.1", "::1", "localhost"}
CORS_ORIGINS = ["http://127.0.0.1:7440", "http://localhost:7440", "http://127.0.0.1:5174", "http://localhost:5174"]
SETTINGS_KEYS = {"budget", "risk", "inaction_hours", "reopen_ratio", "schedule", "key_locations", "preferences", "targets"}


def _secret_file(path: Path, env: str) -> str:
    return secret_file(path, env)


class Service:
    """API 가 쓰는 상태 묶음: 저장소, 런타임, 감시 루프, 토큰."""

    def __init__(self, cfg: dict, store: LiveStore, runner: LiveRunner, watcher: Watcher, *, testing: bool = False,
                 key_transport=None, rate_classes: dict | None = None):
        self.cfg, self.store, self.runner, self.watcher = cfg, store, runner, watcher
        sd = cfg["state_dir"]
        self.tokens = TokenManager(sd / "api_token")
        self.webhook_secret = _secret_file(sd / "webhook_secret", "KEYJIGI_WEBHOOK_SECRET")
        self.testing = testing
        self.secdb = SecurityDB(sd / "security.sqlite")
        self.vault = Vault(Path(cfg.get("vault_dir") or sd / "vault"))
        self.liveness = LivenessChecker(self.vault, self.secdb, transport=key_transport)
        self.tickets = StreamTickets()
        self.rate_classes = rate_classes if rate_classes is not None else (
            {k: (100000, 100000) for k in ("webhook", "decide", "mutate", "read", "keys")} if testing else None)

    @property
    def token(self) -> str:
        return self.tokens.current()

    def drain_async(self) -> None:
        threading.Thread(target=self.watcher.drain, daemon=True).start()


def create_app(svc: Service) -> FastAPI:
    app = FastAPI(title="키지기 실시간 백엔드", version="0.3.0",
                  description="실시간 감시, 승인 큐, 소스 상태, 프로필 원칙, 웹훅, SSE",
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.state.svc = svc
    app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                       allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "Last-Event-ID"], max_age=600)
    store, runner = svc.store, svc.runner

    @app.middleware("http")
    async def guard(request: Request, call_next):
        host = request.client.host if request.client else ""
        if host not in LOOPBACK and not (svc.testing and host == "testclient"):
            return JSONResponse({"error": "loopback_only"}, status_code=403)
        path = request.url.path
        if request.method == "OPTIONS" or path == "/v1/health" or path == "/v1/events" and request.method == "POST":
            return await call_next(request)
        auth = request.headers.get("authorization", "")
        tok = auth[7:] if auth.lower().startswith("bearer ") else ""
        if not tok and path == "/v1/stream":  # 주소에는 60초 1회용 표만 받는다(긴 수명 토큰은 주소에 싣지 않는다)
            if svc.tickets.redeem(request.query_params.get("ticket", "")):
                return await call_next(request)
        if not svc.tokens.check(tok, host):
            if svc.tokens.locked(host):
                return JSONResponse({"error": "locked"}, status_code=429, headers={"Retry-After": "60"})
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        return await call_next(request)

    def idem(request: Request, key: str | None, body: dict, fn) -> JSONResponse:
        if not key:
            raise HTTPException(400, "Idempotency-Key 머리글이 필요하다")
        bsha = sha256(json.dumps(body, sort_keys=True, ensure_ascii=False))
        prev = store.idem_get(key)
        if prev:
            if prev["body_sha256"] != bsha or prev["path"] != request.url.path:
                raise HTTPException(409, "같은 Idempotency-Key 에 다른 요청")
            return JSONResponse(prev["response"], status_code=prev["status_code"], headers={"Idempotent-Replayed": "true"})
        try:
            code, resp = 200, fn()
        except ApprovalNotFound as e:
            code, resp = 404, {"error": "not_found", "detail": str(e)}
        except ValueError as e:
            code, resp = 409, {"error": "conflict", "detail": str(e)}
        resp = jsonable(resp)
        store.idem_put(key, request.method, request.url.path, bsha, code, resp)
        return JSONResponse(resp, status_code=code)

    # ----- 상태 -----
    @app.get("/v1/health")
    def health():
        return {"ok": True, "model": runner.model_name, "profile": runner.profile.id, "at": now_kst().isoformat()}

    @app.get("/v1/sources")
    def sources():
        return {"sources": svc.watcher.status(), "inbox": store.inbox_counts()}

    @app.post("/v1/sources/{name}/poll")
    def poll_source(name: str):
        c = svc.watcher.by_name.get(name)
        if not c:
            raise HTTPException(404, "없는 커넥터")
        res = svc.watcher.poll(c, force=True)
        store.audit("user", "source.poll", name, {"status": res.get("status")})
        svc.drain_async()
        return res

    @app.get("/v1/ledger/raw")
    def raw_ledger(connector: str | None = None, limit: int = 50):
        return {"entries": store.raw_entries(connector, min(limit, 500))}

    @app.get("/v1/inbox")
    def inbox(status: str | None = None, limit: int = 100):
        return {"items": store.inbox(status, min(limit, 500)), "counts": store.inbox_counts()}

    # ----- 승인 큐 -----
    @app.get("/v1/approvals")
    def approvals(status: str | None = "pending", limit: int = 100):
        return {"approvals": store.approvals(None if status == "all" else status, min(limit, 500))}

    @app.get("/v1/approvals/{aid}")
    def approval(aid: str):
        a = store.approval(aid)
        if not a:
            raise HTTPException(404, "없는 승인 요청")
        return a

    def _decide(request: Request, aid: str, body: dict, kind: str, key: str | None):
        actor = str(body.get("actor") or "user")[:64]
        decision = {"type": kind, "args": body.get("args") or {}, "message": body.get("message", "")}
        return idem(request, key, {"aid": aid, **body, "kind": kind}, lambda: runner.resume(aid, decision, actor))

    @app.post("/v1/approvals/{aid}/approve")
    def approve(aid: str, request: Request, body: dict = Body(default={}), idempotency_key: str | None = Header(None)):
        return _decide(request, aid, body, "approve", idempotency_key)

    @app.post("/v1/approvals/{aid}/edit")
    def edit(aid: str, request: Request, body: dict = Body(...), idempotency_key: str | None = Header(None)):
        if not body.get("args"):
            raise HTTPException(400, "args 가 필요하다")
        return _decide(request, aid, body, "edit", idempotency_key)

    @app.post("/v1/approvals/{aid}/reject")
    def reject(aid: str, request: Request, body: dict = Body(default={}), idempotency_key: str | None = Header(None)):
        return _decide(request, aid, body, "reject", idempotency_key)

    # ----- 프로필 원칙 -----
    def _save_profile(data: dict, reason: str, change: dict, actor: str) -> dict:
        if not reason or not str(reason).strip():
            raise HTTPException(400, "change_reason(바꾸는 이유)이 필요하다")
        runner.reload_profile(data)
        v = store.add_profile_version(runner.profile.id, actor, reason, change, data)
        store.audit(actor, "profile.change", f"{runner.profile.id}@v{v}", {"reason": reason, **change})
        store.emit("profile_changed", {"version": v, "reason": reason, **change})
        return {"version": v, "profile": data}

    def _ensure_v1():
        if not store.profile_versions(runner.profile.id):
            store.add_profile_version(runner.profile.id, "system", "처음 불러옴", {"op": "init"}, runner.profile.data)

    @app.get("/v1/profile")
    def profile():
        _ensure_v1()
        vs = store.profile_versions(runner.profile.id)
        return {"profile": runner.profile.data, "version": vs[0]["version"] if vs else 1}

    @app.get("/v1/profile/principles")
    def principles():
        return {"principles": runner.profile.rules}

    @app.post("/v1/profile/principles")
    def add_principle(body: dict = Body(...)):
        _ensure_v1()
        data = json.loads(json.dumps(runner.profile.data))
        p = {k: v for k, v in body.items() if k not in ("change_reason", "actor")}
        if not p.get("label"):
            raise HTTPException(400, "label 이 필요하다")
        p.setdefault("id", f"P-{secrets.token_hex(3)}")
        p.setdefault("type", "note")
        if any(r.get("id") == p["id"] for r in data.get("rules") or []):
            raise HTTPException(409, "같은 id 의 원칙이 있다")
        data.setdefault("rules", []).append(p)
        return _save_profile(data, body.get("change_reason", ""), {"op": "add", "id": p["id"], "after": p}, body.get("actor", "user"))

    @app.put("/v1/profile/principles/{pid}")
    def update_principle(pid: str, body: dict = Body(...)):
        _ensure_v1()
        data = json.loads(json.dumps(runner.profile.data))
        rules = data.get("rules") or []
        i = next((i for i, r in enumerate(rules) if r.get("id") == pid), None)
        if i is None:
            raise HTTPException(404, "없는 원칙")
        before = dict(rules[i])
        rules[i].update({k: v for k, v in body.items() if k not in ("change_reason", "actor", "id")})
        return _save_profile(data, body.get("change_reason", ""), {"op": "update", "id": pid, "before": before, "after": rules[i]},
                             body.get("actor", "user"))

    @app.delete("/v1/profile/principles/{pid}")
    def delete_principle(pid: str, change_reason: str = "", actor: str = "user"):
        _ensure_v1()
        data = json.loads(json.dumps(runner.profile.data))
        rules = data.get("rules") or []
        before = next((r for r in rules if r.get("id") == pid), None)
        if not before:
            raise HTTPException(404, "없는 원칙")
        data["rules"] = [r for r in rules if r.get("id") != pid]
        return _save_profile(data, change_reason, {"op": "delete", "id": pid, "before": before}, actor)

    @app.patch("/v1/profile/settings")
    def settings(body: dict = Body(...)):
        _ensure_v1()
        bad = set(body) - SETTINGS_KEYS - {"change_reason", "actor"}
        if bad:
            raise HTTPException(400, f"바꿀 수 없는 항목: {sorted(bad)}")
        data = json.loads(json.dumps(runner.profile.data))
        before = {k: data.get(k) for k in body if k in SETTINGS_KEYS}
        for k in before:
            data[k] = body[k]
        return _save_profile(data, body.get("change_reason", ""), {"op": "settings", "before": before,
                                                                   "after": {k: body[k] for k in before}}, body.get("actor", "user"))

    @app.get("/v1/profile/history")
    def history():
        _ensure_v1()
        # versions: 사람이 바꾼 프로필 원칙 버전. learned: 거절과 수정에서 학습한 원칙의 변경 이력(ADD, UPDATE, DELETE, REVERT)
        return {"versions": store.profile_versions(runner.profile.id), "learned": runner.principles.history()}

    # ----- 학습한 원칙(거절과 수정에서 생긴 원칙) -----
    @app.get("/v1/principles")
    def learned_principles(active: int = 0):
        return {"principles": runner.principles.list(active_only=bool(active)), "memory": runner.principles.markdown()}

    @app.get("/v1/principles/history")
    def learned_history(rule_id: str = ""):
        return {"history": runner.principles.history(rule_id)}

    def _principle_change(request: Request, rid: str, body: dict, key: str | None, op: str):
        reason = str(body.get("reason") or body.get("change_reason") or "")
        actor = str(body.get("actor") or "user")

        def run():
            if not runner.principles.get(rid):
                raise ApprovalNotFound(rid)
            with runner.lock:
                fn = runner.principles.revert if op == "revert" else runner.principles.delete
                p = fn(rid, reason=reason, actor=actor)
                runner.write_memory()
            store.audit(actor, f"principle.{op}", rid, {"reason": reason})
            store.emit("principle_changed", {"rule_id": rid, "op": op, "reason": reason, "active": p["active"]})
            return {"principle": p, "history": runner.principles.history(rid)}
        return idem(request, key, {"rid": rid, "op": op, **body}, run)

    @app.post("/v1/principles/{rid}/revert")
    def revert_principle(rid: str, request: Request, body: dict = Body(...), idempotency_key: str | None = Header(None)):
        return _principle_change(request, rid, body, idempotency_key, "revert")

    @app.post("/v1/principles/{rid}/disable")
    def disable_principle(rid: str, request: Request, body: dict = Body(...), idempotency_key: str | None = Header(None)):
        return _principle_change(request, rid, body, idempotency_key, "delete")

    @app.get("/v1/examples")
    def examples(limit: int = 50):
        rows = runner.ledger.db.execute("SELECT * FROM judgment_examples ORDER BY at DESC LIMIT ?", (min(limit, 500),)).fetchall()
        return {"examples": [dict(r) for r in rows]}

    @app.get("/v1/usage")
    def usage():
        from ..llm_cost import caps, total_spent
        run_cap, total_cap = caps()
        return {"model": runner.model_name, "meter": runner.meter.summary() if runner.meter else None,
                "total_spent_usd": total_spent(), "caps": {"run_usd": run_cap, "total_usd": total_cap}}

    @app.post("/v1/profile/rollback/{version}")
    def rollback(version: int, body: dict = Body(...)):
        data = store.profile_version_data(runner.profile.id, version)
        if data is None:
            raise HTTPException(404, "없는 버전")
        return _save_profile(data, body.get("change_reason", ""), {"op": "rollback", "to": version}, body.get("actor", "user"))

    @app.get("/v1/profile/memory")
    def memory():
        p = runner.out / "workspace" / "memory" / "AGENTS.md"
        return {"path": str(p.relative_to(runner.state_dir)), "content": p.read_text(encoding="utf-8") if p.exists() else ""}

    # ----- 사건 -----
    @app.post("/v1/events", status_code=202)
    async def webhook(request: Request, x_keyjigi_timestamp: str | None = Header(None),
                      x_keyjigi_signature: str | None = Header(None), idempotency_key: str | None = Header(None)):
        raw = await request.body()
        why = verify_signature(svc.webhook_secret, x_keyjigi_timestamp, raw, x_keyjigi_signature,
                               window_s=SIG_WINDOW_S, nonces=svc.secdb)
        if why == "replay":  # 같은 서명 = 같은 시각과 본문. 다시 처리하지 않고 중복으로 답한다(제공사 재시도와 공격 재전송 모두)
            store.audit("webhook", "event.replayed", "nonce", {"ts": str(x_keyjigi_timestamp)[:16]})
            return {"accepted": True, "replayed": True, "item_key": None, "raw_new": 0, "queued": 0}
        if why:
            store.audit("webhook", "event.rejected", "signature", {"ts": str(x_keyjigi_timestamp)[:16], "why": why})
            raise HTTPException(401, {"missing": "서명 머리글 없음", "stale": "서명 시각이 5분 범위 밖",
                                      "bad_signature": "서명 불일치"}[why])
        try:
            body = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise HTTPException(400, "JSON 아님")
        if not isinstance(body, dict) or not isinstance(body.get("payload"), dict) or not isinstance(body.get("source"), str):
            raise HTTPException(400, "source 와 payload 가 필요하다")
        if body["source"] not in set(runner.rules.get("context_sources", [])) | {
                "secret_scan", "usage_snapshot", "deprecation_notice", "platform_notice", "external_alert", "alert_tick", "user_reply"}:
            raise HTTPException(400, "모르는 source")
        item_key = str(body.get("item_key") or f"webhook:{sha256(raw)[:16]}")[:200]
        if has_control(item_key) or has_control(str(body.get("at") or "")):
            raise HTTPException(400, "item_key 와 at 에 제어 글자를 넣을 수 없다")
        try:
            revision = int(body.get("revision") or 1)
        except (TypeError, ValueError):
            raise HTTPException(400, "revision 은 정수")
        signals = injection_signals(obj_text({k: v for k, v in body["payload"].items() if k != "secret"}))
        if signals:
            store.audit("webhook", "input.injection_signal", item_key, {"signals": signals})
        item = RawItem(item_key=item_key, revision=revision, at=str(body.get("at") or now_kst().isoformat())[:40],
                       source=body["source"], payload=body["payload"], raw=raw,
                       masked_body=json.dumps(isolate_obj(mask_obj({k: v for k, v in body["payload"].items() if k != "secret"})),
                                              ensure_ascii=False))
        counts = svc.watcher.ingest("webhook", [item])
        store.audit("webhook", "event.accepted", item_key, {"source": body["source"], **counts})
        if request.query_params.get("sync") == "1":
            await asyncio.to_thread(svc.watcher.drain)
        else:
            svc.drain_async()
        return {"accepted": True, "item_key": item_key, **counts}

    @app.get("/v1/events")
    def events(limit: int = 50, decision: str | None = None):
        p = runner.out / "runs.jsonl"
        rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []
        if decision:
            rows = [r for r in rows if r["final"]["decision"] == decision]
        appr = {x["id"]: x for x in store.approvals(None, 1000)}
        out = []
        for r in rows[-min(limit, 500):][::-1]:
            br = _brief(r)
            ap = appr.get(br.get("approval_id") or "")
            if ap:  # 실시간에서는 사람 결정과 학습이 승인 시점에 생긴다
                br["approval_status"] = ap["status"]
                res = ap.get("result") or {}
                br["learning"] = res.get("learning") or br.get("learning")
                br["outcome"] = (res.get("learning") or {}).get("outcome") or br.get("outcome")
            br["learned_here"] = [p["rule_id"] for p in runner.principles.list() if p["source_event"] == r["event_id"]]
            out.append(br)
        return {"events": out, "total": len(rows)}

    @app.get("/v1/events/{event_id}")
    def event(event_id: str):
        p = runner.out / "runs.jsonl"
        for l in (p.read_text(encoding="utf-8").splitlines() if p.exists() else []):
            r = json.loads(l)
            if r["event_id"] == event_id:
                memo = runner.out / "workspace" / "cases" / event_id / "memo.md"
                r["case_memo"] = memo.read_text(encoding="utf-8") if memo.exists() else None
                aid = (r.get("action") or {}).get("approval_id")
                r["approval"] = store.approval(aid) if aid else None
                r["learned_here"] = [p for p in runner.principles.list() if p["source_event"] == event_id]
                return r
        raise HTTPException(404, "없는 사건")

    # ----- 보안: 토큰 회전, SSE 표, 키 생존 검증, 점검 -----
    @app.post("/v1/stream/ticket")
    def stream_ticket():
        return {"ticket": svc.tickets.issue(), "ttl_s": int(svc.tickets.ttl)}

    @app.post("/v1/security/token/rotate")
    def rotate_token(body: dict = Body(default={})):
        try:
            svc.tokens.rotate()
        except RuntimeError as e:
            raise HTTPException(409, str(e))
        store.audit(str(body.get("actor") or "user"), "security.token_rotated", "api_token", {})
        return {"rotated": True, "token_file": str(svc.cfg["state_dir"] / "api_token")}

    @app.get("/v1/security/status")
    def security_status():
        sd = svc.cfg["state_dir"]
        return {"vault_backend": svc.vault._backend.name if svc.vault._backend else "not_selected", "keys": len(svc.vault.records()),
                "env_exposure": audit_env(), "file_permissions": audit_files([sd / "api_token", sd / "webhook_secret",
                                                                              sd / "security.sqlite", sd / "vault" / "keys.json"]),
                "policy": {"max_per_hour": runner.policy.max_per_hour, "tools": sorted(runner.policy.specs)},
                "egress_hosts": sorted(runner.egress_hosts())}

    @app.get("/v1/keys")
    def keys():
        recs = []
        for r in svc.vault.records():
            last = svc.secdb.checks(r.label, 1)
            recs.append({"label": r.label, "provider": r.provider, "fingerprint12": r.fingerprint_sha256[:12],
                         "last4": r.last4, "backend": r.backend, "created_at": r.created_at,
                         "last_check": last[0] if last else None, "revocation": svc.secdb.revocation(r.label)})
        return {"keys": recs}

    @app.get("/v1/keys/{label}/checks")
    def key_checks(label: str, limit: int = 50):
        return {"checks": svc.secdb.checks(label, min(limit, 500))}

    def _key_call(label: str, fn):
        try:
            return fn()
        except VaultError as e:
            raise HTTPException(404 if "등록되지 않은" in str(e) else 409, str(e))

    @app.post("/v1/keys/{label}/verify")
    async def key_verify(label: str):
        res = await asyncio.to_thread(_key_call, label, lambda: svc.liveness.check(label, "api"))
        store.audit("user", "key.verify", label, {"state": res.state, "http_status": res.http_status})
        return result_dict(res)

    @app.post("/v1/keys/{label}/revocation")
    def key_revocation(label: str, body: dict = Body(...)):
        d = _key_call(label, lambda: svc.liveness.record_revocation(
            label, accepted=bool(body.get("accepted")), provider_status=body.get("provider_status"), note=str(body.get("note", ""))))
        store.audit(str(body.get("actor") or "user"), "key.revocation_requested", label, {"accepted": d["accepted"]})
        return d

    @app.post("/v1/keys/{label}/revocation/confirm")
    async def key_revocation_confirm(label: str, body: dict = Body(default={})):
        attempts = max(1, min(int(body.get("attempts") or 1), 5))
        interval = max(0.0, min(float(body.get("interval_s") or 0), 60.0))
        d = await asyncio.to_thread(_key_call, label, lambda: svc.liveness.confirm_revocation(label, attempts, interval))
        store.audit("user", "key.revocation_checked", label, {"stage": d["stage"]})
        return d

    # ----- 감사 로그 -----
    @app.get("/v1/audit")
    def audit(limit: int = 200):
        return {"rows": store.audit_rows(min(limit, 1000)), "chain": store.verify_audit()}

    # ----- SSE -----
    @app.get("/v1/stream")
    async def stream(request: Request, last_event_id: str | None = Header(None), after: int | None = None,
                     once: int = 0):
        start = int(after if after is not None else (last_event_id or 0) or 0)

        async def gen():
            last, idle = start, 0.0
            yield "retry: 3000\n\n"
            while True:
                rows = store.stream_after(last)
                for r in rows:
                    last = r["id"]
                    yield f"id: {r['id']}\nevent: {r['type']}\ndata: {json.dumps({'at': r['at'], **r['data']}, ensure_ascii=False)}\n\n"
                if once:
                    return
                if await request.is_disconnected():
                    return
                await asyncio.sleep(1.0)
                idle += 1.0
                if idle >= 15:
                    idle = 0.0
                    yield ": keepalive\n\n"

        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    def _blocked(path: str, reason: str):
        if not reason.startswith("rate:read"):
            store.audit("system", "http.blocked", path[:80], {"reason": reason})
    # 가장 바깥 층(나중에 더한 미들웨어가 바깥이다)
    app.add_middleware(SecurityMiddleware, extra_hosts={"testserver"} if svc.testing else set(), rate_classes=svc.rate_classes,
                       on_block=_blocked, allow_client=lambda h: h in LOOPBACK or (svc.testing and h == "testclient"))
    return app


def _brief(r: dict) -> dict:
    f = r["final"]
    a = r.get("action") or {}
    return {"event_id": r["event_id"], "at": r["at"], "connector": r.get("connector"), "source": r["source"],
            "issue_key": r.get("issue_key"), "summary": (r.get("input") or {}).get("summary"), "decision": f["decision"],
            "reason_code": f["reason_code"], "rules": r.get("rules_applied"), "stage": r.get("stage"),
            "approval": a.get("approval"), "approval_id": a.get("approval_id"), "outcome": a.get("outcome"),
            "outputs": [o.get("path") for o in r.get("outputs") or []],
            "principles_applied": [p for p in (r.get("principles_applied") or []) + (a.get("principles_applied") or [])],
            "similar_cases": len(r.get("similar_cases") or []), "learning": r.get("learning")}


def jsonable(x):
    return json.loads(json.dumps(x, ensure_ascii=False, default=str))


def build_service(cfg: dict, *, testing: bool = False, connectors=None, key_transport=None) -> Service:
    store = LiveStore(cfg["state_dir"] / "live.sqlite")
    runner = LiveRunner(cfg, store)
    watcher = Watcher(cfg, store, runner, connectors=connectors)
    if watcher.sync_inventory():  # 키 목록 맥락 원문을 먼저 넣는다(규칙 엔진과 가짜 제공사가 키를 안다)
        watcher.drain()
    return Service(cfg, store, runner, watcher, testing=testing, key_transport=key_transport)


def write_token_hint(svc: Service) -> str:
    return str(svc.cfg["state_dir"] / "api_token")


def dump_yaml(x) -> str:
    return yaml.safe_dump(x, allow_unicode=True, sort_keys=False)
