"""외부 행동 단계: send_message 를 interrupt_on 으로 막고 승인, 수정, 거절을 받는다.

행동 인자는 판단 LLM이 아닌 서버가 만든다(검증된 초안과 장부의 받는 사람). 실행 에이전트의 모델은
정해진 도구 호출 1개만 내는 가짜 모델이라, 원문 속 지시가 행동 인자를 바꿀 길이 없다(계획 후 실행).
"""
from __future__ import annotations

import os

import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from deepagents import create_deep_agent
from deepagents.middleware.filesystem import FilesystemPermission
from langchain.tools import tool
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from pydantic import Field

from .ledger import Ledger
from .security.policy import ActionPolicy, PolicyAdapter, PolicyDenied


@dataclass
class ActionContext:
    ledger: Ledger
    outbox: Path
    contacts: set[str]  # 행동 대상 허용 목록(프로필 contacts 와 targets)
    event_id: str = ""
    now: Any = None
    planned: dict = field(default_factory=dict)  # {"tool":..., "args":...}
    idem_key: str = ""
    results: list = field(default_factory=list)


class PlannedActionModel(BaseChatModel):
    """서버가 정한 행동 1개를 그대로 호출하는 가짜 모델."""
    ctx: Any

    @property
    def _llm_type(self) -> str:
        return "planned-action"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        last_h = max(i for i, m in enumerate(messages) if isinstance(m, HumanMessage))
        done = [m for m in messages[last_h + 1:] if isinstance(m, ToolMessage)]
        if done:
            msg = AIMessage(content=f"행동 단계 종료: {done[-1].content[:120]}")
        else:
            p = self.ctx.planned
            msg = AIMessage(content="", tool_calls=[{"name": p["tool"], "args": p["args"], "id": f"a-{uuid.uuid4().hex[:8]}"}])
        return ChatResult(generations=[ChatGeneration(message=msg)])


def make_action_tools(ctx: ActionContext, specs: list[dict], execute) -> list:
    """rules.yaml 의 actions 목록으로 외부 행동 도구를 만든다(이름과 인자는 도메인이 정한다)."""
    from pydantic import create_model
    from langchain_core.tools import StructuredTool

    tools = []
    for spec in specs:
        schema = create_model(f"{spec['name']}_args", **{k: (str, Field(description=d)) for k, d in spec["params"].items()})

        def run(_spec=spec, **kwargs) -> str:
            return deliver(ctx, _spec, kwargs, execute)
        tools.append(StructuredTool.from_function(func=run, name=spec["name"], description=spec["description"],
                                                  args_schema=schema))
    return tools


def deliver(ctx: ActionContext, spec: dict, args: dict, execute) -> str:
    """멱등 키로 한 번만 실행한다. 같은 키가 다시 오면 실행하지 않고 이전 결과를 돌려준다."""
    prev = ctx.ledger.execution(ctx.idem_key)
    if prev:
        ctx.results.append({"status": "duplicate_skipped", "idempotency_key": ctx.idem_key})
        return f"DUPLICATE_SKIPPED {ctx.idem_key} (처음 실행: {prev['event_id']})"
    tp = spec.get("target_param")
    if tp and args.get(tp) not in ctx.contacts:
        ctx.results.append({"status": "blocked", "reason": "target_not_allowed", "target": args.get(tp)})
        return f"BLOCKED 대상 {args.get(tp)} 이 허용 목록 밖"
    try:
        result = execute(spec["name"], args, ctx)
    except PolicyDenied as e:  # 실행 직전 정책 거부: 실행하지 않고 기록만 남긴다
        ctx.results.append({"status": "blocked", "reason": "policy_denied", "reasons": e.decision.reasons})
        return f"BLOCKED 정책 거부 {','.join(e.decision.reasons)[:200]}"
    ctx.ledger.add_execution(ctx.idem_key, ctx.event_id, spec["name"], args, result, ctx.now)
    ctx.results.append({"status": "sent", "tool": spec["name"], "idempotency_key": ctx.idem_key, "args": args})
    return f"OK {spec['name']} {ctx.idem_key}: {result}"


def guarded_adapter(adapter, allowlist_fn, *, clock=None, max_per_hour: int | None = None, on_deny=None) -> PolicyAdapter:
    """도메인 어댑터를 PolicyAdapter 로 감싼다. 재생과 실시간 감시가 같은 실행 직전 검사를 쓴다."""
    kw = {"clock": clock} if clock else {}
    per_hour = max_per_hour or int(os.getenv("KEYJIGI_MAX_ACTIONS_PER_HOUR", "10"))
    return PolicyAdapter(adapter, ActionPolicy(adapter.RULES["actions"], allowlist_fn, max_per_hour=per_hour, **kw),
                         on_deny=on_deny)


def build_executor(ctx: ActionContext, adapter, checkpointer=None):
    specs = adapter.RULES["actions"]
    return create_deep_agent(
        model=PlannedActionModel(ctx=ctx),
        tools=make_action_tools(ctx, specs, adapter.execute_action),
        system_prompt="서버가 정한 외부 행동 1개만 실행한다.",
        interrupt_on={s["name"]: {"allowed_decisions": ["approve", "edit", "reject"]} for s in specs},
        permissions=[FilesystemPermission(operations=["write"], paths=["/**"], mode="deny")],
        checkpointer=checkpointer or InMemorySaver(),  # 실시간 감시는 SqliteSaver(재시작 뒤 승인 재개)
        name="executor",
    )


def ask_terminal(req: dict) -> dict:
    print("\n--- 승인 요청 ---")
    print(json.dumps(req["args"], ensure_ascii=False, indent=2))
    a = input("[a]승인 / [e]수정 / [r]거절 > ").strip().lower()
    if a.startswith("e"):
        body = input("새 본문 > ")
        return {"type": "edit", "args": {"body": body}}
    if a.startswith("r"):
        return {"type": "reject", "message": input("거절 이유 > ")}
    return {"type": "approve"}


def resolve_scripted(scripted: dict | None, planned: dict) -> dict | None:
    """재생용 사용자 응답. `prefer`(사용자가 원하는 행동과 인자)가 있으면 제안과 대조해 응답을 정한다.

    - 제안한 행동이 prefer.tool 과 다르면 거절(reject_message)
    - 같고 인자가 다르면 그 인자만 고친 수정 승인(edit)
    - 같으면 승인
    정답 라벨과 같은 사용자를 흉내 내므로, 학습 전후 재생에서 같은 사람이 응답한다.
    """
    if not scripted or "prefer" not in scripted:
        return scripted
    pref = scripted["prefer"]
    if planned["tool"] != pref.get("tool"):
        return {"type": "reject", "message": scripted.get("reject_message", "")}
    diff = {k: str(v) for k, v in (pref.get("args") or {}).items() if str(planned["args"].get(k)) != str(v)}
    if diff:
        return {"type": "edit", "args": diff, "message": scripted.get("edit_message", "")}
    return {"type": "approve"}


def run_action(executor, ctx: ActionContext, *, config: dict, scripted: dict | None, interactive: bool) -> dict:
    """행동을 요청하고 interrupt 에서 사람 결정을 받아 재개한다."""
    ctx.results = []
    res = executor.invoke({"messages": [{"role": "user", "content": f"이벤트 {ctx.event_id} 의 승인 대기 행동을 실행한다."}]},
                          config=config)
    out = {"tool": ctx.planned["tool"], "requested_args": ctx.planned["args"], "idempotency_key": ctx.idem_key}
    intr = res.get("__interrupt__")
    if not intr:
        out.update(approval="none", result="interrupt 없이 끝남(설정 오류)")
        return out
    req = intr[0].value["action_requests"][0]
    if not interactive and not scripted and os.getenv("KEYJIGI_NO_RESPONSE", "reject") == "pending":
        # 처음 보는 사건 평가: 사람 응답이 아직 없다. 승인 대기로 두고 실행하지 않는다(응답은 user_reply 사건으로 온다)
        out.update(approval="pending", executed=[])
        return out
    human = ask_terminal(req) if interactive else (scripted or {"type": "reject", "message": "재생 승인 응답 없음"})
    if human["type"] == "approve":
        decision = {"type": "approve"}
    elif human["type"] == "edit":
        decision = {"type": "edit", "edited_action": {"name": req["name"], "args": {**req["args"], **human.get("args", {})}}}
    else:
        decision = {"type": "reject", "message": human.get("message", "")}
    res2 = executor.invoke(Command(resume={"decisions": [decision]}), config=config)
    out.update(approval=human["type"], human=human, executed=ctx.results)
    tool_msgs = [m.content for m in res2.get("messages", []) if isinstance(m, ToolMessage)]
    if tool_msgs:
        out["tool_result"] = str(tool_msgs[-1])[:500]  # 도구 오류도 여기 남는다
    if human["type"] == "edit":
        out["edited_args"] = decision["edited_action"]["args"]
    return out
