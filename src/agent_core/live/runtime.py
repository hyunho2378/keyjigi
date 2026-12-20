"""실시간 감시 런타임: 재생기(Replayer)와 같은 파이프라인을 영속 상태로 돌린다.

- 상태 폴더(var/live 기본) 하나에 장부(ledger.sqlite), 감시 저장소(live.sqlite), LangGraph 체크포인트(checkpoints.sqlite),
  프로필(profile.yaml), 작업 메모와 원칙 메모리(run/workspace), 기록(run/runs.jsonl, run/traces)이 있다.
- 사전 차단, 규칙 엔진, Deep Agents 판단, 서버 검증, 사건 처리 에이전트는 재생과 같은 코드다.
- act 판정은 실행 에이전트를 interrupt 까지 돌린 뒤 승인 대기 표에 넣고 멈춘다. 체크포인터가 SqliteSaver 라서
  프로세스를 다시 띄워도 같은 thread_id 로 Command(resume=...) 을 보내 이어서 실행한다.
- 외부 행동 대상은 허용 목록(live.yaml allowlist)으로만 제한한다. 목록 밖이면 승인 요청 자체를 만들지 않는다.
- 행동은 정책 엔진(security.policy)을 3번 지난다: 승인 요청 전, 수정 승인 때, 실행 직전(PolicyAdapter).
- 커넥터 원문은 정규화 때 데이터 칸으로 격리한다(security.llm_guard.isolate_obj: 역할 구분자 무력화, 보이지 않는 글자 제거).
- 승인 카드에 들어가는 LLM 출력(초안, 근거 인용)은 비밀값과 외부 링크를 다시 검사한다(scan_output).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import yaml
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from langchain_core.messages import ToolMessage

from ..actions import ActionContext, build_executor
from ..case_agent import principles_markdown
from ..domain_loader import ROOT, load_domain
from ..events import Event, content_sha256
from ..judge import JudgeContext, build_judge
from ..ledger import Ledger, idempotency_key
from ..masking import mask_obj
from ..llm_cost import meter_of
from ..pipeline import Replayer, line, reflect_model, thread_id
from ..principles import Principles
from ..profile import Profile
from ..security.llm_guard import isolate_obj, scan_output, scan_output_obj
from ..security.output_guard import DEFAULT_LINK_HOSTS, OutputGuardAdapter
from ..security.policy import ActionPolicy, PolicyAdapter
from .connectors.base import RawItem
from .store import LiveStore

KST = timezone(timedelta(hours=9))
DEFAULT_CONFIG = ROOT / "domain" / "apikey_guard" / "live.yaml"


class ApprovalNotFound(KeyError):
    pass


def now_kst() -> datetime:
    return datetime.now(KST).replace(microsecond=0)


def load_config(path: Path | None = None) -> dict:
    p = Path(path or os.getenv("KEYJIGI_LIVE_CONFIG") or DEFAULT_CONFIG)
    cfg = yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else {}
    cfg.setdefault("domain", os.getenv("DOMAIN") or "apikey_guard")
    cfg.setdefault("profile", "A")
    cfg["model"] = os.getenv("KEYJIGI_MODEL") or cfg.get("model") or "offline"
    sd = Path(os.getenv("KEYJIGI_LIVE_DIR") or cfg.get("state_dir") or "var/live")
    cfg["state_dir"] = sd if sd.is_absolute() else ROOT / sd
    cfg.setdefault("connectors", {})
    cfg["_path"] = str(p)
    return cfg


def judge_mode(model_spec: str) -> str:
    """실시간 감시는 늘 live 모드로 judge 를 만들고, 모델은 spec(KEYJIGI_MODEL)이 고른다."""
    return "live"


class _LiveClock:
    """실시간 시계: 이벤트 시각을 받아 두되 뒤로 가는 시각도 막지 않는다(늦게 온 원문)."""

    def __init__(self):
        self._now = None

    def set(self, dt):
        self._now = dt

    def now(self):
        return self._now or now_kst()


def normalize(item: RawItem, adapter, connector: str, at: datetime | None = None) -> dict:
    """커넥터 원문을 파이프라인 이벤트로 바꾼다. 비밀값은 여기서 지문과 끝 4자리로 바뀐다."""
    payload = dict(item.payload)
    if "secret" in payload:
        payload = adapter.redact(payload)
    if item.source not in ("calendar", "key_inventory"):
        payload["observed_at"] = item.at
    payload = mask_obj(isolate_obj(payload))
    at = (at or now_kst()).isoformat()
    h = content_sha256(payload)
    eid = f"L-{connector[:8]}-{hashlib.sha256(f'{item.item_key}|{item.revision}'.encode()).hexdigest()[:10]}"
    return {"id": eid, "connector": connector, "item_key": item.item_key, "revision": item.revision, "at": at,
            "source": item.source, "payload": payload, "content_sha256": h}


class LiveRunner(Replayer):
    """영속 상태로 도는 파이프라인. Replayer 의 process 와 finish 를 그대로 쓰고 act 만 승인 대기로 바꾼다."""

    def __init__(self, cfg: dict, store: LiveStore):  # noqa: D401  (Replayer.__init__ 을 부르지 않는다: 폴더를 지우지 않는다)
        self.cfg = cfg
        self.store = store
        self.lock = threading.RLock()
        self.state_dir: Path = cfg["state_dir"]
        self.adapter = OutputGuardAdapter(
            load_domain(cfg["domain"]), set(cfg.get("output_link_hosts") or []) | DEFAULT_LINK_HOSTS,
            on_event=lambda kind, eid, d: store.audit("output_guard", kind, eid, d))
        self.rules = self.adapter.RULES
        self.profile_path = self.state_dir / "profile.yaml"
        if not self.profile_path.exists():
            src = (getattr(self.adapter, "PROFILES_DIR", None) or ROOT / "profiles") / f"{cfg['profile']}.yaml"
            self.state_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy(src, self.profile_path)
        self.profile = Profile.load(self.profile_path)
        self.mode = judge_mode(cfg["model"])
        self.interactive = False
        self.events, self.approvals = [], {}
        self.run_id = f"watch-{self.profile.id}"
        self.out = self.state_dir / "run"
        (self.out / "traces").mkdir(parents=True, exist_ok=True)
        self.ledger = Ledger(self.out / "ledger.sqlite")
        if hasattr(self.adapter, "init_run"):
            self.adapter.init_run(out_dir=self.out, ledger=self.ledger, profile=self.profile)
        self.clock = _LiveClock()
        self.jctx = JudgeContext(ledger=self.ledger, profile=self.profile, rules=self.rules)
        self.judge, self.model_name = build_judge(self.jctx, self.adapter, self.mode, cfg["model"])
        self.meter = meter_of(getattr(self.judge, "model_obj", None))
        self.judge_mode = getattr(self.judge, "judge_mode", "combined")  # Replayer 와 같은 속성(재생 파이프라인이 읽는다)
        self.principles = Principles(self.ledger, self.adapter, model=reflect_model(self.judge, "live"), model_name=self.model_name)
        self.thread_scope = f"watch-{self.profile.id}"
        self.events_dir = self.state_dir
        self.allowlist = set(cfg.get("allowlist") or []) or self.profile.contact_addrs
        self.actx = ActionContext(ledger=self.ledger, outbox=self.out / "outbox.jsonl", contacts=self.allowlist)
        self._ckpt_conn = sqlite3.connect(str(self.state_dir / "checkpoints.sqlite"), check_same_thread=False)
        self.checkpointer = SqliteSaver(self._ckpt_conn)
        self.action_specs = {a["name"]: a for a in self.rules["actions"]}
        self.policy = ActionPolicy(self.rules["actions"], lambda: self.allowlist,
                                   max_per_hour=int((cfg.get("policy") or {}).get("max_actions_per_hour", 10)))
        self.executor = build_executor(self.actx, PolicyAdapter(self.adapter, self.policy, on_deny=self._policy_denied),
                                       checkpointer=self.checkpointer)
        self.retry_probe_done = True  # 실시간에서는 재전송 시험을 하지 않는다
        self.case_agent = None
        self.write_memory()
        try:  # 저장소 이름 → 실제 경로(PR 초안과 모델 호출 위치 찾기)
            import akg_outputs
            for r in ((cfg.get("connectors") or {}).get("deprecations") or {}).get("scan_repos") or []:
                p = Path(r["path"]).expanduser()
                akg_outputs.REPO_PATHS[r["name"]] = p if p.is_absolute() else (ROOT / p).resolve()
        except ImportError:
            pass

    def _policy_denied(self, tool: str, args: dict, decision) -> None:
        self.store.audit("policy", "action.denied", tool, {"reasons": decision.reasons, "stage": "execute"})
        self.store.emit("action_blocked", {"tool": tool, "reason": "policy", "reasons": decision.reasons})

    @staticmethod
    def egress_hosts() -> set[str]:
        from .http import DEFAULT_ALLOWED_HOSTS
        return set(DEFAULT_ALLOWED_HOSTS)

    def close(self) -> None:
        try:
            self._ckpt_conn.close()
        except sqlite3.Error as e:
            self.store.emit("watch_error", {"error": f"checkpoint close: {type(e).__name__}"})

    def case_checkpointer(self):
        return self.checkpointer

    def write_memory(self) -> None:
        ws = self.out / "workspace" / "memory"
        ws.mkdir(parents=True, exist_ok=True)
        (ws / "AGENTS.md").write_text(principles_markdown(self.profile, self.principles.markdown()), encoding="utf-8")

    def refresh_memory(self) -> None:
        self.write_memory()

    def reload_profile(self, data: dict) -> None:
        """프로필을 바꾼다. 같은 객체를 고쳐 판단 도구와 실행 단계가 곧바로 새 원칙을 본다."""
        with self.lock:
            self.profile_path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
            self.profile.data = data
            if not self.cfg.get("allowlist"):
                self.allowlist = self.profile.contact_addrs
                self.actx.contacts = self.allowlist
            self.case_agent = None  # 원칙 메모리를 다시 읽게 한다
            self.write_memory()

    # ----- 이벤트 처리 -----
    def process_row(self, row: dict) -> dict:
        ev = Event(id=row["event_id"], at=datetime.fromisoformat(row["at"]), seq=int(row.get("seq") or 0),
                   source=row["source"], thread_key=row["item_key"], item_key=row["item_key"],
                   revision=int(row["revision"]), content_sha256=row["content_sha256"], payload=row["payload"], expect={})
        with self.lock:
            self.clock.set(ev.at)
            t = time.time()
            try:
                rec = self.process(ev)
            except Exception:
                self.ledger.forget_event(ev.id)  # 반쯤 쓴 기록을 지우고 다시 시도하게 한다
                raise
            rec["elapsed_ms"] = int((time.time() - t) * 1000)
            rec["connector"] = row.get("connector")
            self.write_trace(ev, rec)
            with (self.out / "runs.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(mask_obj(rec), ensure_ascii=False, default=str) + "\n")
        fin = rec["final"]
        self.store.emit("decision", {"event_id": ev.id, "connector": row.get("connector"), "source": ev.source,
                                     "issue_key": rec.get("issue_key"), "decision": fin["decision"],
                                     "reason_code": fin["reason_code"], "rules": rec.get("rules_applied"),
                                     "summary": (rec.get("input") or {}).get("summary"), "stage": rec.get("stage"),
                                     "approval_id": (rec.get("action") or {}).get("approval_id")})
        print(line(rec), flush=True)
        return rec

    def act(self, ev, issue_key: str, final: dict, fkeys: list[str]) -> dict:
        iss = self.ledger.issue(issue_key)
        planned = self.adapter.build_action(final, ev, iss["first_sender"])
        rule = getattr(self, "_cur_rule", None) or {}
        arg_rules = self.principles.apply_args(planned, ev, rule)
        idem = idempotency_key(issue_key, planned["tool"], fkeys)
        spec = self.action_specs[planned["tool"]]
        out = {"tool": planned["tool"], "requested_args": planned["args"], "idempotency_key": idem}
        if arg_rules:
            out["principles_applied"] = arg_rules
        tp = spec.get("target_param")
        target = planned["args"].get(tp) if tp else None
        pd = self.policy.check(planned["tool"], planned["args"])
        if not pd.allowed and not (tp and target not in self.allowlist and pd.reasons == [f"{tp}:not_allowlisted"]):
            out.update(approval="blocked", executed=[{"status": "blocked", "reason": "policy_denied", "reasons": pd.reasons}])
            self.store.audit("policy", "action.denied", ev.id, {"tool": planned["tool"], "reasons": pd.reasons, "stage": "plan"})
            self.store.emit("action_blocked", {"event_id": ev.id, "tool": planned["tool"], "reason": "policy", "reasons": pd.reasons})
            return out
        if tp and target not in self.allowlist:
            out.update(approval="blocked", executed=[{"status": "blocked", "reason": "target_not_allowed", "target": target}])
            self.store.audit("system", "action.blocked", ev.id, {"tool": planned["tool"], "target": target})
            self.store.emit("action_blocked", {"event_id": ev.id, "tool": planned["tool"], "target": target})
            return out
        aid = "apr_" + hashlib.sha256(idem.encode()).hexdigest()[:12]
        if self.store.approval(aid):
            out.update(approval="duplicate", approval_id=aid)  # 같은 행동은 승인 요청도 1번만
            return out
        # 사안 기반 고정 스레드(uuid5): 재시작 뒤에도 같은 스레드에서 interrupt 를 잇는다.
        # 같은 사안에 앞선 대기 요청이 있으면 superseded 로 닫고 새 요청으로 대신한다(rollback)
        tid = thread_id(self.thread_scope, issue_key, "act")
        superseded = self.store.supersede_pending(issue_key, aid)
        if superseded:
            out["superseded"] = superseded
            self.store.audit("system", "approval.superseded", ",".join(superseded), {"by": aid, "issue_key": issue_key})
        self.actx.event_id, self.actx.now, self.actx.planned, self.actx.idem_key = ev.id, ev.at, planned, idem
        self.actx.results = []
        res = self.executor.invoke({"messages": [{"role": "user", "content": f"이벤트 {ev.id} 의 승인 대기 행동을 실행한다."}]},
                                   config={"configurable": {"thread_id": tid}, "metadata": {"event_id": ev.id, "issue_key": issue_key}})
        if not res.get("__interrupt__"):
            out.update(approval="none", result="interrupt 없이 끝남(설정 오류)")
            return out
        out.update(approval="pending", approval_id=aid, thread_id=tid)
        display = self.adapter.display_action(out) if hasattr(self.adapter, "display_action") else {}
        self.store.add_approval({"id": aid, "event_id": ev.id, "issue_key": issue_key, "tool": planned["tool"],
                                 "args": planned["args"], "idempotency_key": idem, "thread_id": tid,
                                 "display": display, "draft": scan_output(final.get("draft", "") or "")[0],
                                 "evidence": scan_output_obj(final.get("evidence_quotes") or [])[0], "reason_code": final["reason_code"],
                                 "context": {"source": ev.source, "at": ev.at.isoformat(),
                                             "rule": {k: rule.get(k) for k in ("decision", "reason_code", "metrics", "action_kind", "rule_ids")},
                                             "principles_applied": [p["rule_id"] for p in (getattr(self, "_cur_applied", None) or [])
                                                                    if p.get("applied")] + [p["rule_id"] for p in arg_rules]}})
        self.store.audit("agent", "approval.requested", aid, {"event_id": ev.id, "tool": planned["tool"]})
        self.store.emit("approval_requested", {"approval_id": aid, "event_id": ev.id, "tool": planned["tool"],
                                               "issue_key": issue_key, "reason_code": final["reason_code"]})
        out["display"] = display
        return out

    def resume(self, aid: str, decision: dict, actor: str) -> dict:
        """승인 대기 행동을 사람 결정으로 재개한다. decision = {type: approve|edit|reject, args?, message?}."""
        row = self.store.approval(aid)
        if not row:
            raise ApprovalNotFound(aid)
        if not self.store.claim_approval(aid, actor):
            raise ValueError(f"이미 처리된 승인 요청({row['status']})")
        try:
            return self._resume(row, decision, actor)
        except Exception:
            self.store.release_approval(aid)
            raise

    def _learn(self, row: dict, kind: str, edited_args: dict | None, message: str, now, actor: str) -> dict:
        """결정 결과 칸, 사람 결정 사례, 원칙 반영(거절과 수정). 결과는 승인 기록과 SSE, 감사 로그에 남는다."""
        ctx = row.get("context") or {}
        rule = ctx.get("rule") or {"reason_code": row.get("reason_code"), "metrics": {}}
        r = self.ledger.db.execute("SELECT payload, source FROM sources WHERE event_id=?", (row["event_id"],)).fetchone()
        payload = json.loads(r["payload"]) if r else {}
        ev = SimpleNamespace(id=row["event_id"], at=now, source=ctx.get("source") or (r["source"] if r else ""), payload=payload)
        outcome = {"approve": "approved_and_sent", "edit": "edited_and_sent", "reject": "rejected_and_suppressed"}[kind]
        self.ledger.record_outcome(row["event_id"], outcome, message)
        self.principles.record_example(ev, rule, {"tool": row["tool"]}, {"type": kind, "message": message}, outcome)
        if kind not in ("reject", "edit"):
            return {"outcome": outcome}
        res = self.principles.reflect(kind=kind, ev=ev, rule=rule, planned={"tool": row["tool"], "args": row["args"]},
                                      edited_args=edited_args, message=message, profile=self.profile, actor=actor)
        res["outcome"] = outcome
        for o in res.get("ops", []):
            if o.get("op") in ("add", "update"):
                self.store.audit(actor, f"principle.{o['op']}", o["rule_id"], {"source_event": row["event_id"], "text": o["text"]})
                self.store.emit("principle_learned", {"rule_id": o["rule_id"], "op": o["op"], "text": o["text"],
                                                      "source_event": row["event_id"], "feedback": kind})
        if any(o.get("op") in ("add", "update") for o in res.get("ops", [])):
            self.write_memory()
        return res

    def _resume(self, row: dict, decision: dict, actor: str) -> dict:
        spec = self.action_specs[row["tool"]]
        kind = decision["type"]
        args = dict(row["args"])
        if kind == "edit":
            extra = set(decision.get("args") or {}) - set(spec["params"])
            if extra:
                raise ValueError(f"고칠 수 없는 인자: {sorted(extra)}")
            args.update({k: str(v) for k, v in (decision.get("args") or {}).items()})
            tp = spec.get("target_param")
            if tp and args.get(tp) not in self.allowlist:
                raise ValueError(f"허용 목록 밖 대상: {args.get(tp)}")
            pd = self.policy.check(row["tool"], args)
            if not pd.allowed:
                self.store.audit("policy", "action.denied", row["id"], {"reasons": pd.reasons, "stage": "edit"})
                raise ValueError(f"정책 거부: {', '.join(pd.reasons)}")
            lg = {"type": "edit", "edited_action": {"name": row["tool"], "args": args}}
        elif kind == "approve":
            lg = {"type": "approve"}
        elif kind == "reject":
            lg = {"type": "reject", "message": decision.get("message", "")}
        else:
            raise ValueError(f"알 수 없는 결정 {kind}")
        with self.lock:
            now = now_kst()
            self.actx.event_id, self.actx.now, self.actx.idem_key = row["event_id"], now, row["idempotency_key"]
            self.actx.planned, self.actx.results = {"tool": row["tool"], "args": row["args"]}, []
            cfg = {"configurable": {"thread_id": row["thread_id"]}}
            state = self.executor.get_state(cfg)
            if not state.next:
                raise ValueError("체크포인트에 멈춘 실행이 없음")
            res = self.executor.invoke(Command(resume={"decisions": [lg]}), config=cfg)
            executed = list(self.actx.results)
            tool_msgs = [m.content for m in res.get("messages", []) if isinstance(m, ToolMessage)]
            ev = SimpleNamespace(id=row["event_id"], at=now)
            sent = any(r.get("status") == "sent" for r in executed)
            result = {"executed": executed, "tool_result": str(tool_msgs[-1])[:500] if tool_msgs else ""}
            if kind in ("approve", "edit") and sent:
                self.ledger.set_status(row["issue_key"], "resolved", f"{kind}d_and_sent", ev)
            elif kind == "reject":
                days = int(self.profile.preferences.get("suppression_days", 7))
                result["suppression"] = self.ledger.add_suppression(
                    scope="issue", key=row["issue_key"], action=row["tool"], now=now, days=days,
                    reopen_if=self.rules["reopen_if"], source_event=row["event_id"], note=decision.get("message", ""))
                self.ledger.set_status(row["issue_key"], "suppressed", "user_rejected", ev)
            result["learning"] = self._learn(row, kind, args if kind == "edit" else None, decision.get("message", ""), now, actor)
        status = {"approve": "approved", "edit": "edited", "reject": "rejected"}[kind]
        self.store.decide_approval(row["id"], status, {"type": kind, "args": args if kind == "edit" else None,
                                                       "message": decision.get("message", "")}, result)
        self.store.audit(actor, f"approval.{kind}", row["id"], {"event_id": row["event_id"], "tool": row["tool"],
                                                                "executed": [r.get("status") for r in executed]})
        self.store.emit("approval_decided", {"approval_id": row["id"], "status": status, "tool": row["tool"],
                                             "executed": [r.get("status") for r in executed]})
        return {"approval_id": row["id"], "status": status, **result}
