"""원칙 메모리: 사람의 거절과 수정을 '학습한 원칙'으로 부분 반영한다.

출처 패턴
- agents-from-scratch `update_memory`와 `MEMORY_UPDATE_INSTRUCTIONS`: 전체 덮어쓰기 금지, 목표 항목만 추가,
  피드백과 직접 충돌한 사실만 수정, 나머지 보존. 거절(ignore)은 분류 선호를, 수정(edit)은 응답 선호를 고친다.
- social-media-agent 반영 지시: 명시된 피드백만 규칙으로 만든다, 과도한 일반화 금지, 새 규칙이 기존과 충돌하면 새 규칙.
- executive-ai-assistant 반영 그래프: 1단계 고칠 칸 고르기, 2단계 칸별 갱신(reflect 단계, 본 흐름 밖).
- mem0 history: 원칙을 고칠 때마다 (old, new, event=ADD|UPDATE|DELETE|REVERT) 줄을 남기고 되돌릴 수 있다.
- executive-ai-assistant fewshot: 사람 결정이 난 사건을 사례 표에 넣고, 다음 판단 때 같은 종류 사례 3건을 붙인다.

원칙은 글(text)과 함께 기계가 적용하는 구조(applies_to, effect, exception, until)를 가진다. 효과는 닫힌 목록이다.
- swap_action: 같은 종류 사건의 행동 제안을 덜 파괴적인 행동으로 바꾼다(예: 키 폐기 대신 한도 낮추기)
- hold: 같은 종류 사건의 개입을 보류(아침 요약)로 낮춘다
- default_args: 같은 행동의 인자 기본값을 사람이 고친 값으로 쓴다
LLM 은 이 목록 안에서 op(add, update, none)와 범위, 글을 고른다. 서버가 목록 밖 값을 버리고 템플릿 제안으로 되돌린다.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from .masking import mask_obj, mask_text

SLOTS = ("action_rule", "action_args")
EFFECTS = {"action_rule": ("swap_action", "hold"), "action_args": ("default_args",)}

MEMORY_UPDATE_INSTRUCTIONS = """너는 키지기의 원칙 메모리 관리자다. 사람의 피드백 1건을 보고 학습한 원칙 목록을 부분 갱신한다.
지켜야 할 4가지:
1. 전체를 다시 쓰지 않는다. 원칙 1개를 더하거나(add), 같은 칸의 원칙 1개를 고치거나(update), 아무것도 하지 않는다(none).
2. 사람이 명시한 피드백만 원칙으로 만든다. 피드백에 없는 선호를 지어내지 않는다.
3. 과도하게 일반화하지 않는다. 범위(프로젝트, 사건 종류)는 피드백이 가리키는 만큼만 잡는다.
4. 피드백과 직접 충돌하는 기존 원칙만 고치고 나머지는 그대로 둔다.
출력은 PrincipleOp JSON 하나다. effect_type 과 projects, reason_codes 는 주어진 후보 안에서만 고른다.
text 는 키지기가 사용자에게 직접 하는 해요체 1~2문장이다("~먼저 여쭤볼게요."처럼 끝낸다). 사건 번호와 내부 키 이름 대신
프로젝트와 사건 종류를 쓰고, 날짜는 "1월 20일" 형식으로 쓴다. 쉼표와 가운뎃점은 쓰지 않는다.
화면에는 서버가 원칙의 구조 칸(effect, applies_to, exception, until)으로 만든 같은 형식의 문장을 보여 주고, 이 글은 기록(llm_text)에 남는다."""


class PrincipleOp(BaseModel):
    """원칙 메모리 갱신 1건."""
    op: Literal["add", "update", "none"] = Field(description="add=새 원칙, update=같은 칸 기존 원칙 수정, none=바꾸지 않음")
    rule_id: str = Field(default="", description="update 일 때 고칠 원칙 id")
    effect_type: Literal["swap_action", "hold", "default_args"] = Field(description="원칙의 효과(후보 안에서)")
    projects: list[str] = Field(default_factory=list, description="원칙이 걸리는 프로젝트(후보 안에서)")
    reason_codes: list[str] = Field(default_factory=list, description="원칙이 걸리는 사건 종류 이유 코드(후보 안에서)")
    keep_exception: bool = Field(default=True, description="거절 때 비용의 배율을 넘으면 원래 행동으로 돌아가는 예외를 둘지")
    text: str = Field(description="키지기가 사용자에게 하는 해요체 원칙 글 1~2문장(쉼표 없이)")
    why: str = Field(default="", description="이 갱신을 고른 이유 1문장")


def _j(x) -> str:
    return json.dumps(x, ensure_ascii=False, default=str)


def _row(r) -> dict:
    d = dict(r)
    for k in ("applies_to", "effect", "exception", "feedback"):
        d[k] = json.loads(d[k]) if d.get(k) else {}
    d["active"] = bool(d.get("active"))
    return d


def learning_on() -> bool:
    return os.getenv("KEYJIGI_LEARN", "1") != "0"


# 읽기 질의는 고정 SQL 문 4개만 쓴다(조건 조각을 이어 붙이지 않는다)
Q_PRINCIPLES_ALL = "SELECT * FROM principles ORDER BY created_at, rule_id"
Q_PRINCIPLES_ACTIVE = "SELECT * FROM principles WHERE active=1 ORDER BY created_at, rule_id"
Q_HISTORY_ALL = "SELECT * FROM principle_history ORDER BY id"
Q_HISTORY_ONE = "SELECT * FROM principle_history WHERE rule_id=? ORDER BY id"


class Principles:
    """장부의 principles, principle_history, judgment_examples 표를 다룬다."""

    def __init__(self, ledger, adapter, *, model=None, model_name: str = ""):
        self.ledger, self.adapter = ledger, adapter
        self.model, self.model_name = model, model_name
        self.enabled = learning_on()

    @property
    def db(self):
        return self.ledger.db

    # ----- 읽기 -----
    def list(self, *, active_only: bool = False) -> list[dict]:
        q = Q_PRINCIPLES_ACTIVE if active_only else Q_PRINCIPLES_ALL
        return [_row(r) for r in self.db.execute(q).fetchall()]

    def get(self, rule_id: str) -> dict | None:
        r = self.db.execute("SELECT * FROM principles WHERE rule_id=?", (rule_id,)).fetchone()
        return _row(r) if r else None

    def history(self, rule_id: str = "") -> list[dict]:
        rows = (self.db.execute(Q_HISTORY_ONE, (rule_id,)) if rule_id else self.db.execute(Q_HISTORY_ALL)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["old"] = json.loads(d["old"]) if d.get("old") else None
            d["new"] = json.loads(d["new"]) if d.get("new") else None
            out.append(d)
        return out

    def markdown(self) -> str:
        """AGENTS.md 의 '학습한 원칙' 절. 사건 처리 에이전트의 memory 로 들어간다."""
        rows = self.list(active_only=True)
        if not rows:
            return ""
        lines = ["## 학습한 원칙(사람 피드백에서 생김)", ""]
        for p in rows:
            lines.append(f"- {p['rule_id']}(v{p['version']}): {p['text']}")
            fb = p.get("feedback") or {}
            lines.append(f"  - 출처: {p['source_event']} {('거절' if fb.get('kind') == 'reject' else '수정')}, "
                         f"사람 이유: {fb.get('reason') or '-'}")
        return "\n".join(lines) + "\n"

    # ----- 적용 -----
    def context(self, ev, rule: dict) -> dict:
        base = {"source": ev.source, "reason_code": rule.get("reason_code", "")}
        if hasattr(self.adapter, "principle_context"):
            base.update(self.adapter.principle_context(ev, rule))
        return base

    @staticmethod
    def _matches(p: dict, ctx: dict, at: datetime) -> bool:
        if p.get("until") and at >= datetime.fromisoformat(p["until"]):
            return False
        for field, allowed in (p.get("applies_to") or {}).items():
            if allowed and ctx.get(field) not in allowed:
                return False
        return True

    def apply_rule(self, rule: dict, ev) -> list[dict]:
        """규칙 엔진 판정(act)에 학습한 원칙(action_rule 칸)을 건다. rule 을 제자리에서 고치고 적용 기록을 돌려준다."""
        if not self.enabled or not rule or rule.get("decision") != "act":
            return []
        ctx = self.context(ev, rule)
        out = []
        for p in self.list(active_only=True):
            if p["slot"] != "action_rule" or not self._matches(p, ctx, ev.at):
                continue
            exc = p.get("exception") or {}
            val = (rule.get("metrics") or {}).get(exc.get("metric", ""))
            if exc and val is not None and float(val) >= float(exc["over"]):
                out.append({"rule_id": p["rule_id"], "applied": False, "why": "exception",
                            "detail": f"{exc['metric']}={val} >= {exc['over']}"})
                continue
            eff = p["effect"]
            before = {"decision": rule["decision"], "action_kind": rule.get("action_kind")}
            if eff["type"] == "swap_action" and rule.get("action_kind") == eff.get("from"):
                rule["action_kind"] = eff["to"]
                if "cost_report" not in rule.get("outputs", []) and eff["to"] == "set_spend_limit":
                    rule["outputs"] = list(rule.get("outputs") or []) + ["cost_report"]
            elif eff["type"] == "hold":
                rule.update(decision="hold", action_kind=None)
            else:
                continue
            rule["rule_ids"] = list(rule.get("rule_ids") or []) + [p["rule_id"]]
            e0 = (rule.get("explain") or "").strip()
            e0 = e0 if not e0 or e0[-1] in ".?!" else e0 + "."
            rule["explain"] = f"{e0} 배운 원칙을 따랐어요. {p['text']}".strip()
            rule.setdefault("learned", []).append(p["rule_id"])
            out.append({"rule_id": p["rule_id"], "applied": True, "effect": eff["type"], "before": before,
                        "after": {"decision": rule["decision"], "action_kind": rule.get("action_kind")},
                        "source_event": p["source_event"], "text": p["text"]})
        return out

    def apply_args(self, planned: dict, ev, rule: dict) -> list[dict]:
        """행동 인자에 학습한 기본값(action_args 칸)을 건다. planned 를 제자리에서 고친다."""
        if not self.enabled or not planned:
            return []
        ctx = self.context(ev, rule or {})
        out = []
        for p in self.list(active_only=True):
            eff = p["effect"]
            if p["slot"] != "action_args" or eff.get("tool") != planned["tool"] or not self._matches(p, ctx, ev.at):
                continue
            before = {k: planned["args"].get(k) for k in eff.get("args") or {}}
            planned["args"].update({k: str(v) for k, v in (eff.get("args") or {}).items()})
            out.append({"rule_id": p["rule_id"], "applied": True, "effect": "default_args", "before": before,
                        "after": dict(eff.get("args") or {}), "source_event": p["source_event"], "text": p["text"]})
        return out

    # ----- 사례(few-shot) -----
    def record_example(self, ev, rule: dict, planned: dict, human: dict, outcome: str) -> None:
        ctx = self.context(ev, rule or {})
        summary = ""
        if hasattr(self.adapter, "example_summary"):
            summary = self.adapter.example_summary(ev, rule or {})
        self.db.execute("INSERT OR REPLACE INTO judgment_examples VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (ev.id, ev.at.isoformat(), ev.source, ctx.get("provider", ""), ctx.get("key_id", ""),
                         ctx.get("project", ""), (rule or {}).get("reason_code", ""), (rule or {}).get("decision", ""),
                         planned.get("tool", ""), human.get("type", ""), mask_text(human.get("message", "") or ""),
                         mask_text(summary), outcome))
        self.db.commit()

    def examples_for(self, ev, rule: dict, limit: int = 3) -> list[dict]:
        """같은 제공자, 같은 프로젝트, 같은 사건 종류 순으로 가까운 사람 결정 사례(벡터 검색 없이 키 일치 점수)."""
        if not self.enabled:
            return []
        ctx = self.context(ev, rule or {})
        rows = [dict(r) for r in self.db.execute("SELECT * FROM judgment_examples WHERE at<=? AND event_id!=?",
                                                 (ev.at.isoformat(), ev.id)).fetchall()]

        def score(r):
            return (2 * (r["reason_code"] == ctx.get("reason_code")) + 2 * (r["project"] == ctx.get("project") != "")
                    + (r["provider"] == ctx.get("provider") != "") + (r["source"] == ctx.get("source")))
        rows = [r for r in rows if score(r) >= 2]
        rows.sort(key=lambda r: (score(r), r["at"]), reverse=True)
        return [{k: r[k] for k in ("event_id", "at", "summary", "reason_code", "tool", "human", "human_reason", "outcome")}
                for r in rows[:limit]]

    # ----- 반영(reflect) -----
    def reflect(self, *, kind: str, ev, rule: dict, planned: dict, edited_args: dict | None, message: str,
                profile, actor: str = "user") -> dict:
        """사람 결정 1건을 원칙 메모리에 반영한다. 1단계 칸 고르기, 2단계 칸별 갱신."""
        res = {"feedback": kind, "slots": [], "ops": []}
        if not self.enabled:
            res["skipped"] = "KEYJIGI_LEARN=0"
            return res
        slots = []
        if kind == "reject":
            slots.append("action_rule")
        elif kind == "edit":
            changed = {k: v for k, v in (edited_args or {}).items() if str((planned.get("args") or {}).get(k)) != str(v)}
            if changed:
                slots.append("action_args")
        res["slots"] = slots
        for slot in slots:
            proposal = self._template(slot, ev=ev, rule=rule, planned=planned, edited_args=edited_args, message=message,
                                      profile=profile)
            if proposal is None:
                res["ops"].append({"slot": slot, "op": "none", "why": "도메인 범위 없음"})
                continue
            op, how = proposal, "template"
            if self.model is not None:
                try:
                    op, how = self._llm_op(slot, proposal, ev=ev, planned=planned, edited_args=edited_args,
                                           message=message), self.model_name
                except Exception as e:  # noqa: BLE001  LLM 실패는 템플릿 제안으로(기록은 남긴다)
                    from .llm_cost import BudgetExceeded
                    if isinstance(e, BudgetExceeded):
                        raise
                    res["llm_error"] = f"{type(e).__name__}: {str(e)[:200]}"
            res["ops"].append(self._commit(op, ev=ev, kind=kind, message=message, planned=planned,
                                           edited_args=edited_args, actor=actor, learned_by=how))
        return res

    def _template(self, slot: str, *, ev, rule, planned, edited_args, message, profile) -> dict | None:
        """모델 없이 같은 결과를 내는 갱신 제안. 범위는 도메인 어댑터(feedback_scope)가 정한다."""
        if not hasattr(self.adapter, "feedback_scope"):
            return None
        scope = self.adapter.feedback_scope(ev, rule or {}, planned, profile)
        if not scope:
            return None
        if slot == "action_rule":
            alt = scope.get("alternative")
            effect = {"type": "swap_action", "from": planned["tool"], "to": alt} if alt else {"type": "hold"}
            applies = dict(scope["applies_to"])
            exception = scope.get("exception") or {}
        else:
            changed = {k: str(v) for k, v in (edited_args or {}).items()
                       if str((planned.get("args") or {}).get(k)) != str(v)}
            effect = {"type": "default_args", "tool": planned["tool"], "args": changed}
            applies = {k: v for k, v in scope["applies_to"].items() if k in ("project",)}
            exception = {}
        p = {"slot": slot, "effect": effect, "applies_to": applies, "exception": exception,
             "until": scope.get("until", "") if slot == "action_rule" else "", "candidates": scope.get("candidates") or {}}
        existing = self._same_slot(p)
        p["op"], p["rule_id"] = ("update", existing["rule_id"]) if existing else ("add", "")
        if existing:  # 범위를 합친다(이유 코드, 프로젝트)
            for k, v in existing["applies_to"].items():
                p["applies_to"][k] = sorted(set(v) | set(p["applies_to"].get(k) or []))
            if existing["effect"].get("type") == "default_args":
                p["effect"]["args"] = {**existing["effect"].get("args", {}), **p["effect"]["args"]}
        p["text"] = self.adapter.describe_principle(p, message) if hasattr(self.adapter, "describe_principle") else message
        return p

    def _same_slot(self, p: dict) -> dict | None:
        for q in self.list(active_only=True):
            if q["slot"] != p["slot"] or q["effect"].get("type") != p["effect"].get("type"):
                continue
            if q["effect"].get("from") != p["effect"].get("from") or q["effect"].get("tool") != p["effect"].get("tool"):
                continue
            if set(q["applies_to"].get("project") or []) & set(p["applies_to"].get("project") or []):
                return q
        return None

    def _llm_op(self, slot: str, proposal: dict, *, ev, planned, edited_args, message) -> dict:
        """agents-from-scratch update_memory: 현재 원칙과 피드백을 주고 구조화 출력(PrincipleOp)을 받는다."""
        from langchain_core.messages import HumanMessage, SystemMessage
        cands = proposal.get("candidates") or {}
        current = [{k: p[k] for k in ("rule_id", "slot", "text", "applies_to", "effect", "exception", "until")}
                   for p in self.list(active_only=True)]
        fb = {"kind": "reject" if slot == "action_rule" else "edit", "event": ev.id, "proposed_tool": planned["tool"],
              "proposed_args": planned.get("args"), "edited_args": edited_args, "human_reason": message}
        user = ("현재 학습한 원칙:\n" + _j(current) + "\n\n사람 피드백:\n" + _j(mask_obj(fb)) +
                "\n\n서버가 계산한 갱신 제안(템플릿):\n" + _j({k: proposal[k] for k in ("op", "rule_id", "effect", "applies_to",
                                                                                     "exception", "until", "text")}) +
                f"\n\n고를 수 있는 effect_type: {list(EFFECTS[slot])}\n고를 수 있는 projects: {cands.get('projects', [])}"
                f"\n고를 수 있는 reason_codes: {cands.get('reason_codes', [])}\n\n"
                "다시 확인: 전체를 다시 쓰지 않는다. 명시된 피드백만 원칙으로 만든다. 과도하게 일반화하지 않는다. "
                "PrincipleOp JSON 하나로 답한다.")
        structured = self.model.with_structured_output(PrincipleOp, method="json_schema")
        r = structured.invoke([SystemMessage(content=MEMORY_UPDATE_INSTRUCTIONS), HumanMessage(content=user)])
        r = PrincipleOp.model_validate(r.model_dump() if hasattr(r, "model_dump") else r)
        return self._validate(r, proposal)

    def _validate(self, r: PrincipleOp, proposal: dict) -> dict:
        """LLM 제안을 닫힌 목록과 후보로 거른다. 벗어난 값은 템플릿 값으로 되돌리고 그 사실을 남긴다."""
        p = json.loads(_j(proposal))
        notes = []
        cands = proposal.get("candidates") or {}
        if r.op == "none":
            p["op"] = "none"
        elif r.op == "update" and r.rule_id and self.get(r.rule_id):
            p["op"], p["rule_id"] = "update", r.rule_id
        if r.effect_type in EFFECTS[p["slot"]] and r.effect_type != p["effect"]["type"]:
            if r.effect_type == "hold":
                p["effect"] = {"type": "hold"}
            else:
                notes.append(f"effect_type {r.effect_type} 은 대안 행동이 없어 템플릿 유지")
        projects = [x for x in r.projects if x in (cands.get("projects") or [])]
        if r.projects and len(projects) != len(r.projects):
            notes.append("후보 밖 프로젝트 제거")
        if projects:
            p["applies_to"]["project"] = sorted(set(projects))
        codes = [x for x in r.reason_codes if x in (cands.get("reason_codes") or [])]
        if r.reason_codes and len(codes) != len(r.reason_codes):
            notes.append("후보 밖 이유 코드 제거")
        if codes and p["slot"] == "action_rule":
            p["applies_to"]["reason_code"] = sorted(set(codes))
        if not r.keep_exception and p["slot"] == "action_rule":
            notes.append("예외(배율) 유지: 서버 규칙 R4 와 같은 안전선")
        text = mask_text(r.text.strip())[:300]
        if text:
            p["llm_text"] = text
        # 화면 문장은 고른 구조 칸으로 다시 만든다(템플릿과 Claude 모두 같은 형식)
        if hasattr(self.adapter, "describe_principle"):
            p["text"] = self.adapter.describe_principle(p, "")
        elif text:
            p["text"] = text
        p["llm_why"], p["validation_notes"] = r.why[:300], notes
        return p

    def _commit(self, p: dict, *, ev, kind: str, message: str, planned: dict, edited_args, actor: str,
                learned_by: str) -> dict:
        if p.get("op") == "none":
            return {"op": "none", "slot": p["slot"], "learned_by": learned_by, "why": p.get("llm_why", "")}
        now = ev.at.isoformat()
        feedback = mask_obj({"kind": kind, "reason": message, "proposed_tool": planned.get("tool"),
                             "proposed_args": planned.get("args"), "edited_args": edited_args})
        old = self.get(p["rule_id"]) if p["op"] == "update" else None
        if old:
            self.db.execute("UPDATE principles SET text=?, applies_to=?, effect=?, exception=?, until=?, source_event=?,"
                            " feedback=?, version=version+1, updated_at=?, learned_by=? WHERE rule_id=?",
                            (p["text"], _j(p["applies_to"]), _j(p["effect"]), _j(p["exception"]), p["until"], ev.id,
                             _j(feedback), now, learned_by, p["rule_id"]))
            event = "UPDATE"
        else:
            n = self.db.execute("SELECT COUNT(*) FROM principles").fetchone()[0] + 1
            p["rule_id"] = f"L-{n}"
            self.db.execute("INSERT INTO principles VALUES (?,?,?,?,?,?,?,?,?,1,1,?,?,?)",
                            (p["rule_id"], p["slot"], p["text"], _j(p["applies_to"]), _j(p["effect"]), _j(p["exception"]),
                             p["until"], ev.id, _j(feedback), now, now, learned_by))
            event = "ADD"
        new = self.get(p["rule_id"])
        self._history(p["rule_id"], event, old, new, ev.id, actor, f"{kind}: {message}", now)
        self.db.commit()
        return {"op": event.lower(), "rule_id": p["rule_id"], "slot": p["slot"], "text": p["text"],
                "effect": p["effect"], "applies_to": p["applies_to"], "exception": p["exception"], "until": p["until"],
                "learned_by": learned_by, "version": new["version"], "source_event": ev.id,
                **({"llm_why": p["llm_why"]} if p.get("llm_why") else {}),
                **({"validation_notes": p["validation_notes"]} if p.get("validation_notes") else {})}

    def _history(self, rule_id, event, old, new, source_event, actor, reason, at) -> None:
        self.db.execute("INSERT INTO principle_history(rule_id, event, old, new, source_event, actor, reason, at)"
                        " VALUES (?,?,?,?,?,?,?,?)", (rule_id, event, _j(old) if old else None, _j(new) if new else None,
                                                     source_event, actor, mask_text(reason), at))

    # ----- 사람 통제: 되돌리기와 끄기 -----
    def revert(self, rule_id: str, *, reason: str, actor: str = "user", at: str | None = None) -> dict:
        """마지막 변경을 되돌린다. ADD 였으면 원칙을 끄고, UPDATE 였으면 이전 값으로 돌린다(mem0 history)."""
        if not reason.strip():
            raise ValueError("되돌리는 이유(reason)가 필요하다")
        cur = self.get(rule_id)
        if not cur:
            raise KeyError(rule_id)
        stack = []  # 되돌리지 않은 변경만 남긴다(REVERT 는 바로 앞 변경 1개를 지운다)
        for h in self.history(rule_id):
            if h["event"] in ("ADD", "UPDATE"):
                stack.append(h)
            elif h["event"] == "REVERT" and stack:
                stack.pop()
        at = at or datetime.now().astimezone().isoformat(timespec="seconds")
        last = stack[-1] if stack else None
        if last and last["event"] == "UPDATE" and last["old"]:
            o = last["old"]
            self.db.execute("UPDATE principles SET text=?, applies_to=?, effect=?, exception=?, until=?, source_event=?,"
                            " feedback=?, active=?, version=version+1, updated_at=? WHERE rule_id=?",
                            (o["text"], _j(o["applies_to"]), _j(o["effect"]), _j(o["exception"]), o["until"],
                             o["source_event"], _j(o["feedback"]), int(o["active"]), at, rule_id))
        else:
            self.db.execute("UPDATE principles SET active=0, version=version+1, updated_at=? WHERE rule_id=?", (at, rule_id))
        new = self.get(rule_id)
        self._history(rule_id, "REVERT", cur, new, cur["source_event"], actor, reason, at)
        self.db.commit()
        return new

    def delete(self, rule_id: str, *, reason: str, actor: str = "user", at: str | None = None) -> dict:
        if not reason.strip():
            raise ValueError("끄는 이유(reason)가 필요하다")
        cur = self.get(rule_id)
        if not cur:
            raise KeyError(rule_id)
        at = at or datetime.now().astimezone().isoformat(timespec="seconds")
        self.db.execute("UPDATE principles SET active=0, version=version+1, updated_at=? WHERE rule_id=?", (at, rule_id))
        new = self.get(rule_id)
        self._history(rule_id, "DELETE", cur, new, cur["source_event"], actor, reason, at)
        self.db.commit()
        return new


def snapshot(store: Principles) -> dict:
    """기록용 요약(out/<run>/principles.json, API)."""
    return {"principles": store.list(), "history": store.history(),
            "examples": [dict(r) for r in store.db.execute("SELECT * FROM judgment_examples ORDER BY at").fetchall()]}


def summarize(rows: list[dict]) -> Any:
    return [{"rule_id": p["rule_id"], "text": p["text"], "active": p["active"], "version": p["version"]} for p in rows]
