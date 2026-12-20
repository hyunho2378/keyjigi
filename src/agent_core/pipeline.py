"""재생기: 이벤트를 가상 시계로 한 건씩 흘려 사전 차단, 판단, 서버 검증, 승인, 장부 기록까지 처리한다."""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import time
import uuid
from datetime import datetime
from pathlib import Path

import yaml
from langsmith import traceable
from langsmith.run_helpers import get_current_run_tree

from .actions import ActionContext, build_executor, deliver, guarded_adapter, resolve_scripted, run_action
from .clock import VirtualClock
from .domain_loader import ROOT, load_domain
from .events import load_events
from .judge import READ_TOOLS, JudgeContext, Verdict, build_judge, event_message, verdict_from
from .research import EmptyResponse, run_research
from .ledger import Ledger, fact_key, idempotency_key
from .llm_cost import BudgetExceeded, meter_of, safe_error
from .masking import mask_obj
from .pregate import pregate
from .principles import Principles, snapshot as principles_snapshot
from .profile import Profile
from .security.llm_guard import injection_signals, isolate_obj, obj_text
from .validate import _norm, apply_rules, validate


def tracing_on() -> bool:
    from .tracing import enabled
    return enabled()


THREAD_NS = uuid.uuid5(uuid.NAMESPACE_URL, "https://keyjigi.local/threads")


def thread_id(scope: str, issue_key: str, stage: str, extra: str = "") -> str:
    """사안(issue_key) 기반 고정 스레드 ID(executive-ai-assistant cron_graph 의 MD5 UUID 와 같은 생각, 여기서는 uuid5).

    같은 사안의 실행 단계(act)는 늘 같은 스레드라 재시작 뒤에도 같은 체크포인트에서 interrupt 를 이어 간다.
    사건 처리(case)는 사안과 사건 번호로 나눠, 원칙 메모리를 사건마다 새로 읽는다.
    """
    return str(uuid.uuid5(THREAD_NS, f"{scope}|{issue_key}|{stage}|{extra}"))


def reflect_model(judge, mode: str):
    """원칙 갱신(reflect)에 쓸 모델. 오프라인과 안티그래비티는 템플릿으로 같은 결과를 낸다."""
    m = getattr(judge, "model_obj", None)
    if os.getenv("KEYJIGI_REFLECT_LLM", "1") == "0" or m is None or mode in ("offline", "neon"):
        return None
    if str(getattr(m, "_llm_type", "")).startswith(("offline", "antigravity")):
        return None
    return m


DECISION_GROUP = {"ask": "hold"}  # 자기 일관성 다수결에서 ask 와 hold 는 같은 칸(사용자에게 묻는 쪽)


class Replayer:
    def __init__(self, *, profile_id: str, mode: str, events_dir: Path, out_root: Path, interactive: bool = False,
                 scenario: bool = False, run_name: str = ""):
        from .security.output_guard import OutputGuardAdapter
        self.output_guard_events: list[dict] = []
        # 결과물 출력 방어(이름과 경로 검사, 심볼릭 링크 제거, 키 원문과 위험 명령과 허용 밖 링크 지우기)를 재생에도 건다
        from .security.output_guard import DEFAULT_LINK_HOSTS
        dom = load_domain()
        self.adapter = OutputGuardAdapter(dom, set(dom.RULES.get("output_link_hosts") or []) | DEFAULT_LINK_HOSTS,
                                          on_event=lambda kind, eid, d: self.output_guard_events.append(
                                              {"event_id": eid, "kind": kind, **(d or {})}))
        self.rules = self.adapter.RULES
        if not scenario:  # 도메인 폴더에 events/가 있으면 그것을 쓴다(시나리오 재생은 받은 폴더 그대로)
            events_dir = getattr(self.adapter, "EVENTS_DIR", None) or events_dir
        self.events_dir = events_dir
        profiles_dir = getattr(self.adapter, "PROFILES_DIR", None) or (ROOT / "profiles")
        self.profile = Profile.load(profiles_dir / f"{profile_id}.yaml")
        self.mode = mode
        self.interactive = interactive
        self.events = load_events(events_dir)
        only = [x.strip() for x in os.getenv("EVENTS_ONLY", "").split(",") if x.strip()]
        if only:  # 일부 사건만 재생(맥락 이벤트 C는 늘 포함)
            self.events = [e for e in self.events if e.id in only or not e.id.startswith("E")]
        appr = events_dir / "approvals.yaml"
        self.approvals = yaml.safe_load(appr.read_text(encoding="utf-8")) if appr.exists() else {}
        self.run_id = run_name or f"{mode}-{self.profile.id}{os.getenv('RUN_SUFFIX', '')}"  # 모델 비교 실행은 접미사로 나눈다
        self.out = out_root / self.run_id
        if self.out.exists():
            shutil.rmtree(self.out)  # 실행마다 새 장부
        self.out.mkdir(parents=True)
        (self.out / "traces").mkdir()
        self.ledger = Ledger(self.out / "ledger.sqlite")
        if hasattr(self.adapter, "init_run"):
            self.adapter.init_run(out_dir=self.out, ledger=self.ledger, profile=self.profile)
        self.clock = VirtualClock()
        self.jctx = JudgeContext(ledger=self.ledger, profile=self.profile, rules=self.rules)
        os.environ["KEYJIGI_RUN_ID"] = self.run_id  # 비용 장부 줄에 실행 이름을 붙인다
        self.judge, self.model_name = build_judge(self.jctx, self.adapter, mode)
        self.judge_mode = getattr(self.judge, "judge_mode", "combined")
        self.meter = meter_of(getattr(self.judge, "model_obj", None))
        self.principles = Principles(self.ledger, self.adapter, model=reflect_model(self.judge, mode), model_name=self.model_name)
        # 체크포인트는 실행 폴더의 SQLite(SqliteSaver): 실행 에이전트 interrupt 와 사건 처리 대화가 파일에 남는다
        from langgraph.checkpoint.sqlite import SqliteSaver
        self._ckpt_conn = sqlite3.connect(str(self.out / "checkpoints.sqlite"), check_same_thread=False)
        self.checkpointer = SqliteSaver(self._ckpt_conn)
        self.actx = ActionContext(ledger=self.ledger, outbox=self.out / "outbox.jsonl", contacts=self.profile.contact_addrs)
        # 실행 직전 정책 검사(PolicyAdapter): 실시간 감시와 같은 정책을 재생에도 건다. 속도 상한은 가상 시계로 잰다
        self.exec_adapter = guarded_adapter(self.adapter, lambda: self.actx.contacts,
                                            clock=lambda: self.clock.now().timestamp(), on_deny=self._policy_denied)
        self.policy_denials: list[dict] = []
        self.executor = build_executor(self.actx, self.exec_adapter, checkpointer=self.checkpointer)
        self.action_specs = {a['name']: a for a in self.rules['actions']}
        self.retry_probe_done = False
        self.case_agent = None
        self.thread_scope = self.run_id

    def _policy_denied(self, tool: str, args: dict, decision) -> None:
        self.policy_denials.append({"event_id": self.actx.event_id, "tool": tool, "reasons": decision.reasons})

    def stage(self, name: str) -> None:
        if self.meter is not None:
            self.meter.stage = name

    def run(self) -> list[dict]:
        records = []
        started, t0 = datetime.now().astimezone().isoformat(timespec="seconds"), time.time()
        stopped = None
        from . import tracing
        tracing.setup()  # 추적이 켜져 있을 때만 가림 함수를 단 Client 를 전역으로 등록한다
        with (self.out / "runs.jsonl").open("w", encoding="utf-8") as f:
            for ev in self.events:
                self.clock.set(ev.at)
                t1 = time.time()
                try:
                    rec = self.handle(ev, langsmith_extra={
                        "metadata": {"event_id": ev.id, "profile": self.profile.id, "mode": self.mode, "domain": self.adapter.NAME,
                                     "run": self.run_id, "model": self.model_name, "judge_mode": self.judge_mode},
                        "tags": ["replay", self.run_id], "name": f"event:{ev.id}"})
                except BudgetExceeded as e:  # 비용 상한: 여기서 멈춘다(판정을 꾸며 채우지 않는다)
                    stopped = {"reason": "budget", "event_id": ev.id, "detail": str(e)}
                    print(f"# 비용 상한으로 멈춤: {ev.id} {e}", flush=True)
                    break
                except Exception as e:  # noqa: BLE001  사건 1건의 예외는 그 사건만 event_failed 로 남기고 다음 사건으로 간다
                    if isinstance(getattr(e, "__cause__", None), BudgetExceeded):
                        stopped = {"reason": "budget", "event_id": ev.id, "detail": str(e.__cause__)}
                        print(f"# 비용 상한으로 멈춤: {ev.id} {e.__cause__}", flush=True)
                        break
                    rec = self.event_failed(ev, e)
                    rec["elapsed_ms"] = int((time.time() - t1) * 1000)
                    f.write(json.dumps(mask_obj(rec), ensure_ascii=False, default=str) + "\n")
                    f.flush()
                    records.append(rec)
                    print(line(rec), flush=True)
                    continue
                rec["elapsed_ms"] = int((time.time() - t1) * 1000)
                self.write_trace(ev, rec)
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()
                records.append(rec)
                print(line(rec), flush=True)
        snap = principles_snapshot(self.principles)
        (self.out / "principles.json").write_text(json.dumps(snap, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        meta = {"run_id": self.run_id, "profile": self.profile.id, "profile_name": (self.profile.data.get("user") or {}).get("name", ""),
                "mode": self.mode, "model": self.model_name, "judge_mode": self.judge_mode,
                "domain": self.adapter.NAME, "events": len(records), "tracing": tracing_on(),
                "started_at": started, "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "elapsed_s": round(time.time() - t0, 1),
                "events_dir": str(Path(self.events_dir).resolve().relative_to(ROOT)) if str(Path(self.events_dir).resolve()).startswith(str(ROOT)) else str(self.events_dir),
                "learning": {"enabled": self.principles.enabled, "reflect_model": self.principles.model_name if self.principles.model else "template",
                             "principles": len(snap["principles"]), "active": sum(p["active"] for p in snap["principles"]),
                             "history": len(snap["history"]), "examples": len(snap["examples"])},
                "threads": {"act": "uuid5(run|issue_key|act)", "case": "uuid5(run|issue_key|case|event)",
                            "checkpointer": "SqliteSaver(checkpoints.sqlite)"}}
        if self.meter is not None:
            meta["usage"] = self.meter.summary()
        meta["output_guard"] = {"events": len(self.output_guard_events),
                                "refused": sum(e["kind"] == "output.refused" for e in self.output_guard_events),
                                "sanitized": sum(e["kind"] == "output.sanitized" for e in self.output_guard_events)}
        meta["llm_fallbacks"] = sum(1 for r in records if r.get("llm_fallback"))
        meta["event_failed"] = [r["event_id"] for r in records if r.get("event_failed")]
        meta["format_incomplete"] = [r["event_id"] for r in records if ((r.get("input") or {}).get("format") or {}).get("incomplete")]
        if stopped:
            meta["stopped"] = stopped
        (self.out / "run_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        self._ckpt_conn.close()
        tracing.flush()
        if stopped:
            raise BudgetExceeded(stopped["detail"])
        return records

    def event_failed(self, ev, e: Exception) -> dict:
        """사건 처리 중 예외: 반쯤 쓴 장부 기록을 지우고, 보류(확인 질문)로 기록만 남긴다. 실행은 다음 사건으로 이어 간다."""
        cleanup_error = None
        try:
            self.ledger.forget_event(ev.id)
        except Exception as ce:  # noqa: BLE001  장부 정리 실패는 기록만
            cleanup_error = safe_error(ce)
        exp = {k: v for k, v in (ev.expect or {}).items() if k != "profiles"}
        exp.update(((ev.expect or {}).get("profiles") or {}).get(self.profile.id, {}))
        err = safe_error(e)
        import traceback
        tb = traceback.extract_tb(e.__traceback__)
        where = [f"{Path(t.filename).name}:{t.lineno}" for t in tb[-3:]]  # 파일 이름과 줄 번호만(값은 남기지 않는다)
        final = {"decision": "hold", "reason_code": "event_failed", "evidence_quotes": [], "draft": "",
                 "decided_by": "isolation", "held_reason": f"사건 처리 중 오류({err[:200]}), 원문 확인 필요",
                 "judgment": {"checklist": [], "risk_signals": [], "principle_checks": [], "counter_evidence": [err[:200]],
                              "expected_loss_if_silent": {"krw": 0, "hours": 0, "basis": "처리하지 못한 사건"},
                              "confidence": 0.3, "decision": "hold", "decision_reason": "사건 처리 중 오류",
                              "user_message": "", "source": "isolation",
                              "confirm_question": "처리하지 못한 알림이 있습니다. 원문을 직접 확인해 줄 수 있나요?"}}
        rec = {"run_id": self.run_id, "event_id": ev.id, "case": str(ev.id).startswith("E"), "scene": (ev.expect or {}).get("scene", ""),
               "at": ev.at.isoformat(), "profile": self.profile.id, "mode": self.mode, "model": self.model_name,
               "source": ev.source, "issue_key": "", "input": {"item_key": ev.item_key, "revision": ev.revision, "facts": {},
                                                               "summary": "", "text": ""},
               "expect": {k: exp[k] for k in ("decision", "reason_code", "evidence") if k in exp},
               "stage": "event_failed", "event_failed": True, "error": err, "error_where": where, "final": final, "rules_applied": [],
               "match": (exp.get("decision") == "hold")}
        if cleanup_error:
            rec["cleanup_error"] = cleanup_error
        try:
            path = self.out / "traces" / f"{ev.id}.json"
            path.write_text(json.dumps(mask_obj({"event_id": ev.id, "run_id": self.run_id, "source": ev.source,
                                                 "event_failed": True, "error": err, "final": final}),
                                       ensure_ascii=False, indent=2), encoding="utf-8")
            rec["trace_file"] = str(path.relative_to(self.out))
        except OSError as oe:
            rec["trace_error"] = type(oe).__name__
        return rec

    @traceable(run_type="chain", name="event",
               process_inputs=lambda d: {"event_id": d["ev"].id, "at": d["ev"].at.isoformat(), "source": d["ev"].source},
               process_outputs=lambda r: {k: r.get(k) for k in ("event_id", "stage", "final", "arbitration", "action", "learning")})
    def handle(self, ev) -> dict:
        """이벤트 1건의 추적 뿌리: 판단(process)과 반영(reflect)을 한 trace 에 묶고, 판정과 최종 주체를 메타데이터로 단다."""
        rec = self.process(ev)
        # 반영(reflect) 단계: 사람 결정을 원칙 메모리에 반영하고, 다음 이벤트 전에 확정한다
        self.reflect(ev, rec)
        rt = get_current_run_tree() if tracing_on() else None
        if rt is not None:
            from .tracing import record_meta, record_tags
            rt.metadata.update(record_meta(rec))
            rt.tags = list(dict.fromkeys((rt.tags or []) + record_tags(rec)))
        return rec

    @traceable(run_type="chain", name="reflect",
               process_inputs=lambda d: {"event_id": d["ev"].id, "approval": ((d["rec"].get("action") or {}).get("approval"))})
    def reflect(self, ev, rec: dict) -> None:
        """사람 결정(거절, 수정)을 원칙 메모리에 반영한다(executive-ai-assistant 반영 그래프를 본 흐름 뒤 단계로)."""
        act = rec.get("action") or {}
        if act.get("approval") not in ("reject", "edit"):
            return
        self.stage("reflect")
        human = act.get("human") or {}
        res = self.principles.reflect(kind=act["approval"], ev=ev, rule=rec.get("rule") or {},
                                      planned={"tool": act["tool"], "args": act.get("requested_args") or {}},
                                      edited_args=act.get("edited_args"), message=human.get("message", "") or "",
                                      profile=self.profile)
        rec["learning"] = res
        if any(o.get("op") in ("add", "update") for o in res.get("ops", [])):
            self.refresh_memory()

    def refresh_memory(self) -> None:
        from .case_agent import write_memory
        write_memory(self.out, self.profile, self.principles.markdown())

    def write_trace(self, ev, rec: dict) -> None:
        """로컬 추적 기록: 입력, 근거, 도구 호출, 최종 행동이나 보류 사유. LangSmith 키가 없어도 남는다."""
        act = rec.get("action") or {}
        f = rec["final"]
        trace = {"event_id": ev.id, "run_id": self.run_id, "at": rec["at"], "source": ev.source,
                 "input": {"text": rec["input"].get("text"), "facts": rec["input"]["facts"]},
                 "rule": rec.get("rule"), "pregate": {k: rec["pregate"][k] for k in ("result", "reason_code", "rule_ids", "reopen", "flags")},
                 "tool_calls": (rec.get("llm") or {}).get("tool_calls", []),
                 "llm_verdict": (rec.get("llm") or {}).get("raw_verdict"), "validation": rec.get("validation"),
                 "evidence": f.get("evidence_quotes"), "final": f,
                 "outcome": ({"action": act.get("tool"), "approval": act.get("approval"), "executed": act.get("executed"),
                              "suppression": act.get("suppression")} if act else
                             {"hold_reason": f.get("held_reason")} if f["decision"] == "hold" else {"silent_reason": f["reason_code"]}),
                 "outputs": rec.get("outputs", []), "langsmith_trace_id": rec.get("trace_id"), "elapsed_ms": rec.get("elapsed_ms"),
                 "principles_applied": rec.get("principles_applied") or [], "similar_cases": rec.get("similar_cases") or [],
                 "learning": rec.get("learning"), "threads": rec.get("threads")}
        path = self.out / "traces" / f"{ev.id}.json"
        trace = mask_obj(trace)  # 추적 파일에도 비밀값 원문이 남지 않게 한 번 더 가린다
        path.write_text(json.dumps(trace, ensure_ascii=False, indent=2), encoding="utf-8")
        rec["trace_file"] = str(path.relative_to(self.out))

    @traceable(run_type="chain", name="process_event",
               process_inputs=lambda d: {"event_id": d["ev"].id, "at": d["ev"].at.isoformat(), "source": d["ev"].source,
                                         "item_key": d["ev"].item_key, "revision": d["ev"].revision})
    def process(self, ev) -> dict:
        now = self.clock.now()
        a = self.adapter
        ev.payload_raw_ok = ev.hash_ok           # 해시는 수집 원본 기준으로 먼저 확인한다
        # 입구 검사: 사건 종류별 payload 스키마(필수, 선택 칸). 형식 불완전이면 규칙 판정 대신 미확정 경로로 간다
        fmt = a.check_payload(ev) if hasattr(a, "check_payload") else None
        ev.payload = a.redact(ev.payload)        # 비밀값은 장부와 프롬프트, 추적에 들어가기 전에 가린다
        signals = injection_signals(obj_text(ev.payload))
        ev.payload = isolate_obj(ev.payload)     # 원문 속 역할 구분자와 보이지 않는 글자를 무력화한다(실시간 정규화와 같은 격리)
        issue_key = a.issue_key(ev)
        sender = a.sender(ev.payload)
        text = a.render_source(ev.payload)
        facts = a.extract_facts(ev.payload)
        rt = get_current_run_tree() if tracing_on() else None
        exp = {k: v for k, v in ev.expect.items() if k != "profiles"}
        exp.update((ev.expect.get("profiles") or {}).get(self.profile.id, {}))
        rec = {"run_id": self.run_id, "event_id": ev.id, "case": ev.id.startswith("E"), "scene": ev.expect.get("scene", ""),
               "at": ev.at.isoformat(), "profile": self.profile.id,
               "mode": self.mode, "model": self.model_name, "source": ev.source, "issue_key": issue_key,
               "input": {"item_key": ev.item_key, "revision": ev.revision, "content_sha256": ev.content_sha256,
                         "hash_ok": ev.payload_raw_ok, "sender": sender, "facts": facts,
                         "summary": text.splitlines()[0] if text else "", "text": text,
                         "injection_signals": signals},
               "expect": {k: exp[k] for k in ("decision", "reason_code", "evidence") if k in exp},
               "trace_id": str(rt.trace_id) if rt else None,
               "trace_metadata_event_id": (rt.metadata or {}).get("event_id") if rt else None}
        if fmt and (fmt.get("problems") or fmt.get("warnings") or fmt.get("unknown_source")):
            rec["input"]["format"] = fmt

        # 1. 사전 차단(LLM 없음). 장부에 넣기 전 상태로 본다
        gate = pregate(ev, ledger=self.ledger, profile=self.profile, rules=self.rules, adapter=a,
                       issue_key=issue_key, sender=sender, facts=facts, text=text)
        rec["pregate"] = {k: v for k, v in gate.items() if k != "domain_rule"}
        rec["rule"] = gate.get("domain_rule")
        rec["judge_mode"] = self.judge_mode
        if rec["rule"] and rec["rule"].get("tier", "gray") == "gray":
            # 학습한 원칙(거절과 수정에서 생긴 원칙)을 규칙 기본값에 건다. 안전 하한(floor)에는 걸지 않는다
            applied = self.principles.apply_rule(rec["rule"], ev)
            if applied:
                rec["principles_applied"] = applied
                if gate["result"] != "pass":  # 규칙만 방식: 원칙이 바꾼 규칙 기본값이 최종
                    gate["result"], gate["reason_code"] = rec["rule"]["decision"], rec["rule"]["reason_code"]
                    gate["rule_ids"] = rec["rule"]["rule_ids"]
            if gate["result"] == "pass":
                rec["similar_cases"] = self.principles.examples_for(ev, rec["rule"])
        fkeys = [fact_key(issue_key, k, v) for k, v in facts.items()]
        rec["facts_already_notified"] = bool(fkeys) and len(self.ledger.notified(fkeys)) == len(fkeys)

        # 장부 기록(원문과 사실)
        self.ledger.add_source(ev, issue_key, sender, text)
        self.ledger.ensure_issue(issue_key, sender, ev)
        self.ledger.add_facts(issue_key, facts, ev)

        if gate["result"] != "pass":
            final = {"decision": gate["result"], "reason_code": gate["reason_code"], "evidence_quotes": [], "draft": ""}
            if rec["rule"]:
                final.update(evidence_quotes=rec["rule"]["evidence"], evidence_source="rule_fill" if rec["rule"]["evidence"] else "none",
                             decided_by="rule")
                if final["decision"] == "hold":
                    final["held_reason"] = rec["rule"]["explain"]
                r = rec["rule"]
                if r.get("judgment"):  # 판정 상세(위험 신호, 원칙 대조, 반대 근거, 예상 손실, 확신도, 한 문장, 확인 질문)
                    j = dict(r["judgment"])
                    if j.get("decision") != final["decision"]:  # 학습한 원칙이 규칙 기본값을 바꾼 경우
                        j.update(decision=final["decision"], user_message="", decision_reason=f"학습한 원칙 적용: {j.get('decision_reason', '')}")
                    final["judgment"] = j
                why = ("안전 하한(규칙 확정)" if r.get("tier") == "floor" else "규칙만 방식, 규칙 기본값")
                rec["arbitration"] = {"rule_only": {"decision": r["decision"], "reason_code": r["reason_code"],
                                                    "action": r.get("action_kind"), "tier": r.get("tier", "gray")},
                                      "llm": None, "final": {"decision": final["decision"], "reason_code": final["reason_code"],
                                                             "action": r.get("action_kind") if final["decision"] == "act" else None},
                                      "winner": "rule", "why": why}
            else:
                rec["arbitration"] = {"rule_only": None, "llm": None, "final": {"decision": final["decision"],
                                      "reason_code": final["reason_code"], "action": None}, "winner": "rule",
                                      "why": "사전 차단(원본 변조, 같은 내용, 맥락 원문)"}
                final["judgment"] = {
                    "checklist": ["원문이 수집 뒤 바뀌지 않았나", "같은 내용이 이미 왔나", "판단할 사건인가, 맥락 원문인가"],
                    "risk_signals": [], "principle_checks": [],
                    "counter_evidence": [f"사전 차단: {gate['reason_code']}"],
                    "expected_loss_if_silent": {"krw": 0, "hours": 0, "basis": "판단할 사건이 아님"},
                    "confidence": 0.95, "decision": final["decision"], "decision_reason": f"사전 차단({gate['reason_code']})",
                    "user_message": "", "source": "pregate"}
                if final["decision"] in ("hold", "ask"):
                    final["judgment"]["confirm_question"] = "원문이 바뀌었습니다. 다시 확인해 줄 수 있나요?"
            return self.finish(rec, ev, issue_key, "pregate", final, gate["rule_ids"], fkeys)

        if gate["reopen"]:
            self.ledger.deactivate_suppressions(issue_key)
            self.ledger.set_status(issue_key, "open", f"reopen:{','.join(gate['reopen'])}", ev)

        # 2-0. 근거 조사(규칙이 모르는 사건 종류): 원문에서 도메인이 정한 칸을 뽑아 위험도표에 넣는다
        if rec["rule"] and self.judge_mode != "rule" and getattr(a, "research_needed", None) and a.research_needed(rec["rule"]):
            rec["research"] = self.research(ev, text, rec["rule"])

        # 2. Deep Agents 판단(읽기 도구만)
        self.jctx.as_of, self.jctx.event_id, self.jctx.current_item, self.jctx.log = now, ev.id, (ev.item_key, ev.revision), []
        self.jctx.learned = self.principles.markdown() if self.principles.enabled else ""
        meta = {"event_id": ev.id, "at": ev.at.isoformat(), "source": ev.source, "thread_key": ev.thread_key,
                "item_key": ev.item_key, "revision": ev.revision, "issue_key": issue_key, "sender": sender,
                "facts": facts, "reopened_fields": gate["reopen"], "pregate_flags": gate["flags"]}
        if rec["rule"] and self.judge_mode != "llm":
            meta["computed"] = rec["rule"]["metrics"]  # 서버가 계산한 수치(판정은 알려 주지 않는다). LLM만 방식에서는 뺀다
        if rec.get("similar_cases"):
            meta["similar_cases"] = rec["similar_cases"]
        if [p for p in rec.get("principles_applied") or [] if p.get("applied")]:
            meta["learned_principles"] = [p["text"] for p in rec["principles_applied"] if p.get("applied")]
        self.stage("judge")
        def judge_once(suffix: str = ""):
            cfg = {"configurable": {"thread_id": f"{self.run_id}:{ev.id}:judge{suffix}"},
                   "metadata": {"event_id": ev.id, "profile": self.profile.id, "stage": "judge" + suffix},
                   "tags": ["judge"], "run_name": f"judge:{ev.id}{suffix}", "recursion_limit": 40}
            res = self.judge.invoke({"messages": [{"role": "user", "content": event_message(meta)}]}, config=cfg)
            sr = verdict_from(res)
            if sr is None:  # 모델이 Verdict 없이 끝나면 같은 대화에서 1번만 다시 요청한다
                rec["verdict_retry"] = True
                res = self.judge.invoke({"messages": [{"role": "user", "content":
                      "판정을 아직 내지 않았다. 지금 Verdict 도구를 한 번 불러 decision, reason_code, action, evidence_quotes, rationale, draft를 낸다."}]}, config=cfg)
                sr = verdict_from(res)
            return dict(sr or {}), res["messages"]

        try:
            raw, msgs = judge_once()
            if "decision" not in raw:
                rec["error"] = "no_verdict: 모델이 Verdict를 내지 않음"
                raw = {"decision": "hold", "reason_code": "needs_more_context", "evidence_quotes": [], "draft": ""}
            # 자기 일관성: 결합 방식에서 LLM 이 규칙 기본값과 다른 결정을 내면 같은 사건을 2번 더 판단해 다수결을 본다.
            # 다수결이 없으면(3번 모두 다름) 보류와 확인 질문으로 둔다. 표본 수는 KEYJIGI_SELF_CONSISTENCY(기본 3, 1이면 끔)
            n_sc = int(os.getenv("KEYJIGI_SELF_CONSISTENCY", "3"))
            rule_dec = (rec.get("rule") or {}).get("decision")
            offline = str(self.model_name).startswith("offline")
            if (n_sc > 1 and not offline and self.judge_mode == "combined" and rule_dec and not rec.get("error")
                    and raw.get("decision") != rule_dec):
                samples = [raw]
                for i in range(1, n_sc):
                    try:
                        r2, m2 = judge_once(f":sc{i}")
                    except BudgetExceeded:
                        raise
                    except Exception as e:  # noqa: BLE001  표본 1개 실패는 기록하고 건너뛴다
                        rec.setdefault("self_consistency_errors", []).append(safe_error(e))
                        r2, m2 = {}, []
                    if "decision" in r2:
                        samples.append(r2)
                        msgs = list(msgs) + list(m2)
                from collections import Counter as _C
                votes = _C(DECISION_GROUP.get(x["decision"], x["decision"]) for x in samples)
                top, cnt = votes.most_common(1)[0]
                majority = top if cnt * 2 > len(samples) else None
                rec["self_consistency"] = {"n": len(samples), "votes": dict(votes), "majority": majority,
                                           "agreement": round(cnt / len(samples), 2), "first": raw.get("decision")}
                if majority is None:
                    raw = {**raw, "decision": "hold", "reason_code": "needs_more_context", "action": "none",
                           "rationale": f"같은 사건 {len(samples)}번 판단이 갈림({dict(votes)}), 확인 질문으로 둔다",
                           "confirm_question": raw.get("confirm_question") or "판단이 갈리는 사건입니다. 어떻게 처리할지 정해 줄 수 있나요?"}
                elif DECISION_GROUP.get(raw.get("decision"), raw.get("decision")) != majority:
                    raw = next(x for x in samples if DECISION_GROUP.get(x["decision"], x["decision"]) == majority)
            calls = [{"name": tc["name"], "args": tc["args"]} for m in msgs if getattr(m, "tool_calls", None) for tc in m.tool_calls]
            # 근거 인용은 에이전트가 이번에 받은 도구 결과(서버가 만든 글) 안에서만 허용한다
            tool_text = "\n\n".join(str(m.content) for m in msgs
                                     if getattr(m, "type", "") == "tool" and getattr(m, "name", "") != "Verdict")
            tool_msgs = [(getattr(m, "name", "") or "", _norm(str(m.content))) for m in msgs
                         if getattr(m, "type", "") == "tool" and getattr(m, "name", "") != "Verdict"]
        except BudgetExceeded:
            raise
        except Exception as e:  # 모델 오류는 보류로 남긴다(꾸미지 않는다)
            if isinstance(getattr(e, "__cause__", None), BudgetExceeded):
                raise e.__cause__
            raw, calls = {"decision": "hold", "reason_code": "needs_more_context", "evidence_quotes": [], "draft": ""}, []
            tool_text, tool_msgs = "", []
            rec["error"] = safe_error(e)
            if isinstance(e, EmptyResponse):  # 빈 응답: 1번 다시 물은 뒤(judge._structured)에도 비면 규칙 기본값(finalize)
                rec["error"] = "empty_response: " + rec["error"]
        if str(rec.get("error", "")).startswith(("empty_response", "no_verdict")):
            rec["llm_fallback"] = {"reason": rec["error"].split(":", 1)[0], "retries": 1, "used": "rule_default"}
        rec["llm"] = {"tool_calls": calls, "read_tools_used": sorted({c["name"] for c in calls if c["name"] != "Verdict"}),
                      "raw_verdict": raw}
        if rec.get("self_consistency"):
            rec["llm"]["self_consistency"] = rec["self_consistency"]

        # 3. 서버 검증과 명시 규칙
        visible = "\n\n".join(r["text"] for r in self.ledger.sources_for(issue_key=issue_key, as_of=now,
                                                                       window_h=self.rules.get("thread_window_hours", 72)))
        if hasattr(a, "related_text"):
            visible += "\n\n" + a.related_text(ev, issue_key, self.ledger, now)
        visible += "\n\n" + tool_text
        v, report = validate(raw, rules=self.rules, visible_text=visible, contacts=self.profile.contact_addrs)
        # 이번 판단에서 읽기 도구가 돌려준 글 안에 있는 인용(도구로 확인한 근거). 결합 방식의 상향 조건이 이 수를 본다
        tnorm = _norm(tool_text)
        rec["llm"]["tool_quotes"] = [q for q in dict.fromkeys(v.get("evidence_quotes") or []) if _norm(q) and _norm(q) in tnorm]
        # 인용마다 그 글을 돌려준 읽기 도구(판단 권한의 근거 종류: 일정, 이력, 원칙)
        rec["llm"]["quote_tools"] = {q: sorted({n for n, t in tool_msgs if _norm(q) in t}) for q in rec["llm"]["tool_quotes"]}
        # 인자 제안 가운데 도구 결과에 실제로 있는 값만(대상 파일)
        rec["llm"]["signal_quotes_ok"] = [x.get("quote") for x in (raw.get("risk_signals") or [])
                                          if isinstance(x, dict) and x.get("quote") and _norm(x["quote"]) and _norm(x["quote"]) in tnorm]
        rec["llm"]["grounded"] = {"target_files": [x for x in (raw.get("target_files") or [])
                                                   if isinstance(x, str) and _norm(x) and _norm(x) in tnorm]}
        v, rule_ids = apply_rules(v, profile=self.profile, now=now, facts=facts, deadline=a.deadline(facts))
        v, more = a.extra_rules(v, self.profile, now, facts)
        rule_ids += more
        rec["validation"] = report
        if hasattr(a, "finalize") and gate.get("domain_rule"):
            v, rids = a.finalize(v, rec, {"rule": gate["domain_rule"]}, self.profile)
            rule_ids = list(dict.fromkeys(rids + rule_ids))
        return self.finish(rec, ev, issue_key, "judge", v, rule_ids, fkeys)

    def finish(self, rec: dict, ev, issue_key: str, stage: str, final: dict, rule_ids: list[str], fkeys: list[str]) -> dict:
        rec.update(stage=stage, final=final, rules_applied=rule_ids)
        rec["match"] = final["decision"] == (rec.get("expect") or {}).get("decision")
        if final["decision"] in ("act", "ask"):
            self.ledger.mark_notified(fkeys, ev.id)
        if hasattr(self.adapter, "make_outputs"):
            rec["outputs"] = self.outputs_for(rec, ev, issue_key, final, rule_ids)
        if final["decision"] == "act":
            self._cur_rule = rec.get("rule") or {}
            self._cur_applied = rec.get("principles_applied") or []
            rec["action"] = self.act(ev, issue_key, final, fkeys)
            rec["threads"] = {**(rec.get("threads") or {}), "act": rec["action"].get("thread_id")}
        self.ledger.add_decision(ev, issue_key, stage, final, rule_ids)
        if hasattr(self.adapter, "after_decision"):  # 채널로 온 사람 응답(거절)도 승인 화면 거절과 같게 장부에 남긴다
            note = self.adapter.after_decision(ev, issue_key, final, self.ledger, self.profile, self.rules)
            if note:
                rec["ledger_note"] = note
        act = rec.get("action") or {}
        if act.get("approval") in ("approve", "edit", "reject"):
            # 결정 결과 칸(agno decision log outcome)과 사람 결정 사례(few-shot)
            outcome = {"approve": "approved_and_sent", "edit": "edited_and_sent", "reject": "rejected_and_suppressed"}[act["approval"]]
            reason = (act.get("human") or {}).get("message", "") or ""
            self.ledger.record_outcome(ev.id, outcome, reason)
            self.principles.record_example(ev, rec.get("rule") or {}, {"tool": act["tool"]}, act.get("human") or {}, outcome)
            act["outcome"] = outcome
        rec["issue_status_after"] = (self.ledger.issue(issue_key) or {}).get("status")
        return rec

    def outputs_for(self, rec: dict, ev, issue_key: str, final: dict, rule_ids: list[str]) -> list[dict]:
        """act 와 hold 는 사건 처리 에이전트(case_lead → evidence-researcher, drafter)가 근거와 결과물, 메모를 만든다."""
        use_case = (os.getenv("CASE_AGENT", "1") != "0" and final["decision"] in ("act", "hold")
                    and hasattr(self.adapter, "make_output"))
        if not use_case:
            return self.adapter.make_outputs(final, ev, self.out)
        from .case_agent import CaseContext, build_case_agent, case_meta, run_case
        if self.case_agent is None:
            self.cctx = CaseContext(jctx=self.jctx, adapter=self.adapter, out_dir=self.out)
            self.case_agent = build_case_agent(self.cctx, getattr(self.judge, "model_obj", None),
                                               checkpointer=self.case_checkpointer(), profile=self.profile,
                                               learned=self.principles.markdown())
        self.cctx.ev, self.cctx.final = ev, final
        self.jctx.as_of, self.jctx.event_id, self.jctx.current_item = ev.at, ev.id, (ev.item_key, ev.revision)
        meta = case_meta(ev, issue_key, final, rec.get("rule"), rule_ids, (rec.get("input") or {}).get("facts") or {})
        tid = thread_id(self.thread_scope, issue_key, "case", ev.id)
        rec["threads"] = {**(rec.get("threads") or {}), "case": tid}
        self.stage("case")
        try:
            rec["case_agent"] = run_case(self.case_agent, self.cctx, meta, thread_id=tid)
        except Exception as e:  # noqa: BLE001  사건 처리 실패는 기록하고 결과물은 직접 만든다
            if isinstance(e, BudgetExceeded) or isinstance(getattr(e, "__cause__", None), BudgetExceeded):
                raise
            rec["case_agent"] = {"error": safe_error(e)}
            return self.adapter.make_outputs(final, ev, self.out)
        return list(self.cctx.outputs)

    def research(self, ev, text: str, rule: dict) -> dict:
        """근거 조사 서브에이전트(research.run_research). 모델이 없으면 도메인의 원문 필드 단서를 쓴다."""
        a = self.adapter
        model = getattr(self.judge, "model_obj", None)
        offline = model is None or str(self.model_name).startswith("offline") or str(getattr(model, "_llm_type", "")).startswith(
            ("offline", "antigravity"))
        self.stage("research")
        if offline:
            res = {"fields": a.research_offline(ev, text), "verified": [], "dropped": [], "source": "offline", "retries": 0}
        else:
            res = run_research(model, a, ev, text)
        res["applied"] = a.apply_research(rule, res["fields"], ev)
        self.stage("judge")
        return mask_obj(res)

    def case_checkpointer(self):
        return self.checkpointer

    def act(self, ev, issue_key: str, final: dict, fkeys: list[str]) -> dict:
        iss = self.ledger.issue(issue_key)
        planned = self.adapter.build_action(final, ev, iss["first_sender"])
        arg_rules = self.principles.apply_args(planned, ev, getattr(self, "_cur_rule", None) or {})
        self.actx.event_id, self.actx.now, self.actx.planned = ev.id, ev.at, planned
        self.actx.idem_key = idempotency_key(issue_key, planned["tool"], fkeys)
        tid = thread_id(self.thread_scope, issue_key, "act")
        cfg = {"configurable": {"thread_id": tid},
               "metadata": {"event_id": ev.id, "profile": self.profile.id, "stage": "action", "issue_key": issue_key},
               "tags": ["action"], "run_name": f"action:{ev.id}"}
        scripted = resolve_scripted(self.approvals.get(ev.id), planned)
        out = run_action(self.executor, self.actx, config=cfg, scripted=scripted, interactive=self.interactive)
        out["thread_id"] = tid
        if arg_rules:
            out["principles_applied"] = arg_rules
        sent = any(r.get("status") == "sent" for r in out.get("executed", []))
        if out["approval"] in ("approve", "edit") and sent:
            self.ledger.set_status(issue_key, "resolved", {"approve": "approved_and_sent", "edit": "edited_and_sent"}[out["approval"]], ev)
            if not self.retry_probe_done:  # 멱등 키 확인: 같은 행동을 한 번 더 보내 본다
                self.retry_probe_done = True
                out["retry_probe"] = deliver(self.actx, self.action_specs[planned["tool"]],
                                             out.get("edited_args") or planned["args"],
                                             getattr(self, "exec_adapter", self.adapter).execute_action)
        elif out["approval"] == "reject":
            days = int(self.profile.preferences.get("suppression_days", 7))
            out["suppression"] = self.ledger.add_suppression(
                scope="issue", key=issue_key, action=planned["tool"], now=ev.at, days=days,
                reopen_if=self.rules["reopen_if"], source_event=ev.id, note=out["human"].get("message", ""))
            self.ledger.set_status(issue_key, "suppressed", "user_rejected", ev)
        if hasattr(self.adapter, "display_action"):  # 화면 표시용 한국어(기록 필드는 그대로)
            out["display"] = self.adapter.display_action(out)
        return out


def line(rec: dict) -> str:
    f = rec["final"]
    act = rec.get("action", {})
    extra = f" | 승인={act.get('approval')}" if act else ""
    strip = rec.get("validation", {}).get("stripped_quotes")
    extra += f" | 지운 근거 {len(strip)}건" if strip else ""
    rules = f" | 규칙={','.join(rec['rules_applied'])}" if rec.get("rules_applied") else ""
    return f"[{rec['profile']}] {rec['event_id']} {rec['at'][5:16]} {rec['stage']:<7} {f['decision']:<6} {f['reason_code']}{rules}{extra}"
