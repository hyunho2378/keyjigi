"""근거 조사 서브에이전트(evidence-extractor): 규칙이 모르는 사건 종류의 원문에서 도메인이 정한 칸을 뽑는다.

일반 경로(도메인 무관):
1. 도메인 어댑터가 `research_needed(rule)` 로 조사가 필요한 사건을 고른다(규칙이 사건 종류를 모를 때).
2. 이 모듈이 원문을 `<untrusted_source>`(매번 새 경계값)로 감싸 모델에 넘기고, 도메인 스키마(`RESEARCH_SCHEMA`, pydantic)로
   구조화 출력을 받는다. 도구도 파일 쓰기도 없다. 판정은 내지 않는다.
3. 서버가 `*_quote` 칸을 원문과 글자 그대로 대조한다. 원문에 없는 인용이면 그 값(같은 이름의 칸)을 기본값으로 되돌린다.
4. 도메인 어댑터가 `apply_research(rule, found, ev)` 로 값을 자기 위험도표에 넣는다.

빈 응답이나 형식 오류는 1번 다시 묻고, 그래도 안 되면 도메인의 `research_offline`(원문 필드 단서) 값을 쓰고 기록을 남긴다.
"""
from __future__ import annotations

import re
from typing import Any

from .masking import mask_text


class EmptyResponse(RuntimeError):
    """모델이 빈 응답(글도 도구 호출도 구조화 출력도 없음)을 돌려줬다."""


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def verify_quotes(found: dict, schema, text: str) -> tuple[dict, list[str], list[str]]:
    """*_quote 칸을 원문과 대조한다. (정리한 값, 확인된 칸, 버린 칸)."""
    t = _norm(text)
    out = dict(found)
    ok, dropped = [], []
    fields = getattr(schema, "model_fields", {})
    for name in list(found):
        if not name.endswith("_quote"):
            continue
        base = name[: -len("_quote")]
        q = _norm(found.get(name) or "")
        if q and q in t:
            ok.append(base)
            continue
        out[name] = ""
        if base in fields and found.get(base) not in (None, "", "unknown"):
            out[base] = fields[base].default
            dropped.append(base)
    return out, ok, dropped


def run_research(model: Any, adapter, ev, text: str, *, invoke=None) -> dict:
    """근거 조사 1건. 돌려주는 값: {fields, verified, dropped, source, error?, retries}.

    invoke(messages) 를 주면 그것으로 부른다(시험용). 없으면 model.with_structured_output(스키마).
    """
    from langchain_core.messages import HumanMessage, SystemMessage

    from .security.llm_guard import wrap_untrusted
    schema = adapter.RESEARCH_SCHEMA
    msgs = [SystemMessage(content=adapter.RESEARCH_PROMPT),
            HumanMessage(content="아래 원문 1건에서 값을 뽑는다.\n" + wrap_untrusted(text, item_key=ev.item_key,
                                                                                revision=ev.revision, current="true"))]
    err, retries = None, 0
    for attempt in range(2):  # 빈 응답이나 형식 오류는 1번만 다시 묻는다
        try:
            if invoke is None:
                invoke = model.with_structured_output(schema, method="json_schema").invoke
            v = invoke(msgs)
            if v is None or (isinstance(v, dict) and not v):
                raise EmptyResponse("근거 조사 빈 응답")
            d = v.model_dump() if hasattr(v, "model_dump") else dict(v)
            d = schema.model_validate(d).model_dump()
            fields, ok, dropped = verify_quotes(d, schema, text)
            return {"fields": fields, "verified": ok, "dropped": dropped, "source": "llm", "retries": retries}
        except Exception as e:  # noqa: BLE001
            from .llm_cost import BudgetExceeded
            if isinstance(e, BudgetExceeded) or isinstance(getattr(e, "__cause__", None), BudgetExceeded):
                raise
            err = e
            retries = attempt + 1 if attempt == 0 else retries
    fb = adapter.research_offline(ev, text) if hasattr(adapter, "research_offline") else {}
    return {"fields": fb, "verified": [], "dropped": [], "source": "fallback", "retries": 1,
            "error": mask_text(f"{type(err).__name__}: {str(err)[:200]}")}
