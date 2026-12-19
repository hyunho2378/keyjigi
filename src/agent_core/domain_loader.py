"""domain/<이름>/adapter.py 를 불러온다. 주제를 바꿀 때는 DOMAIN 환경변수만 바꾼다.

필수 함수가 없으면 오류, 선택 함수가 없으면 아래 기본값을 채운다. 규약 전문은 domain/README.md.
"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

REQUIRED = ["issue_key", "sender", "render_source", "extract_facts", "build_action", "offline_policy"]

DEFAULT_ACTIONS = [{
    "name": "send_message",
    "description": "외부로 메시지를 보낸다. 외부 영향이 있어 사람 승인 뒤에만 실행된다.",
    "params": {"to": "받는 사람 주소", "subject": "제목", "body": "본문"},
    "target_param": "to",
}]


def _redact(payload: dict) -> dict:
    """비밀값 가리기. 기본은 그대로 둔다."""
    return payload


def _pregate_hook(ev, ctx) -> dict | None:
    """도메인 전용 LLM 없는 차단. {"result": "silent"|"hold", "reason_code": ...} 또는 None."""
    return None


def _deadline(facts: dict) -> str | None:
    """조용한 시간 예외 판단에 쓰는 마감 시각."""
    return facts.get("due_at") or facts.get("event_at")


def _extra_tools(ctx) -> list:
    return []


def _extra_rules(v: dict, profile, now, facts: dict):
    """프로필의 도메인 전용 명시 규칙. (판정, 적용 규칙 ID 목록)을 돌려준다."""
    return v, []


def _execute_action(name: str, args: dict, ctx) -> str:
    """승인된 외부 행동의 실제 실행. 기본은 로컬 outbox 기록(실제 발송 없음)."""
    with ctx.outbox.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"tool": name, "idempotency_key": ctx.idem_key, "event_id": ctx.event_id,
                            "at": ctx.now.isoformat(), **args}, ensure_ascii=False) + "\n")
    return "sent(local outbox)"


OPTIONAL = {"redact": _redact, "pregate_hook": _pregate_hook, "deadline": _deadline,
            "extra_tools": _extra_tools, "extra_rules": _extra_rules, "execute_action": _execute_action}


def load_domain(name: str | None = None):
    name = name or os.getenv("DOMAIN") or "generic"
    path = ROOT / "domain" / name / "adapter.py"
    spec = importlib.util.spec_from_file_location(f"domain_{name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for fn in REQUIRED + ["RULES", "PROMPT"]:
        if not hasattr(mod, fn):
            raise AttributeError(f"domain/{name}/adapter.py 에 {fn} 이 없다")
    for fn, default in OPTIONAL.items():
        if not hasattr(mod, fn):
            setattr(mod, fn, default)
    mod.RULES.setdefault("actions", DEFAULT_ACTIONS)
    mod.RULES.setdefault("context_sources", [])
    mod.NAME = name
    return mod
