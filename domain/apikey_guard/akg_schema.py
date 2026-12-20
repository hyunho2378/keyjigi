"""사건 종류별 payload 스키마(필수 칸, 선택 칸)와 입구 검사.

필수 칸은 규칙 엔진이 그 종류의 판정을 내리는 데 꼭 쓰는 칸만 둔다. 외부 원문은 형식이 제각각이라 필수를 넓히면
멀쩡한 사건까지 미확정 경로로 빠진다.
- 필수 칸이 없거나 타입이 틀리면 '형식 불완전'(problems)이다. 파이프라인은 그 사건을 처리하되 규칙 판정 대신
  미확정 경로(근거 조사와 LLM 판단, 모델이 없으면 보류와 확인 질문)로 보낸다.
- 선택 칸의 타입이 틀리면 경고(warnings)만 남긴다. 엔진과 렌더는 안전 접근으로 그 칸을 없는 값처럼 다룬다.
- 목록 칸의 항목(호출 위치, 키, 저장소, 작업)은 항목 스키마로 검사한다.
"""
from __future__ import annotations

import math
from datetime import date, datetime

# 타입 이름: str, int(정수, bool 제외), num(정수나 실수, bool 제외), bool, dict, list, datetime(ISO 8601 시각 글), date(YYYY-MM-DD)
# 이름 끝의 ? 는 None 허용
SCHEMAS: dict[str, dict] = {
    "secret_scan": {
        "required": {"secret": "str"},
        "optional": {"alert_number": "int", "repo": "str?", "visibility": "str?", "path": "str?", "line": "int?",
                     "commit": "str?", "commit_message": "str?", "secret_type": "str?", "validity": "str?",
                     "publicly_leaked": "bool?", "surface": "str?", "push_result": "str?", "bypass_reason": "str?",
                     "note": "str?"},
    },
    "usage_snapshot": {
        "required": {"key_id": "str", "window_start": "datetime", "window_end": "datetime", "hour_cost_krw": "num",
                     "requests": "num", "day_to_date_krw": "num", "server_requests": "num"},
        "optional": {"provider": "str?", "key_last4": "str?", "models": "dict?", "month_to_date_krw": "num?",
                     "errors": "dict?", "credit_remaining_krw": "num?", "max_tokens_per_request": "num?",
                     "source_ips": "list?", "avg_input_tokens": "num?", "usual_avg_input_tokens": "num?"},
    },
    "deprecation_notice": {
        "required": {"model": "str", "retire_at": "date", "repo": "str?", "matches": "list"},
        "optional": {"provider": "str?", "announced_at": "str?", "replacement": "str?", "url": "str?",
                     "repo_status": "str?", "error_log": "list?"},
        "items": {"matches": {"kind": "str", "path": "str", "line": "int", "text": "str"}},
    },
    "platform_notice": {
        "required": {"platform": "str"},
        "optional": {"from": "str?", "subject": "str?", "body": "str?", "projected_month_krw": "dict?"},
    },
    "user_reply": {
        "required": {"action": "str"},
        "optional": {"key_id": "str?", "request_event": "str?", "response": "str?", "message": "str?",
                     "effective": "dict?", "channel": "str?", "verified": "bool?"},
    },
    "external_alert": {
        "required": {"opened_at": "datetime"},
        "optional": {"tool": "str?", "key_id": "str?", "summary": "str?", "billing_note": "str?", "action_taken": "str?"},
    },
    "alert_tick": {
        "required": {"alert_item": "str"},
        "optional": {"key_id": "str?", "check": "str?", "checked_at": "datetime?", "elapsed_minutes": "num?"},
    },
    "key_inventory": {
        "required": {"keys": "list", "repos": "list"},
        "optional": {"deployments": "list?", "notebooks": "list?", "images": "list?", "sites": "list?", "chat": "list?"},
        "items": {"keys": {"key_id": "str"}, "repos": {"repo": "str"}},
    },
    "calendar": {
        "required": {"jobs": "list"},
        "items": {"jobs": {"start": "datetime", "end": "datetime"}},
    },
}


def known(source: str) -> bool:
    return source in SCHEMAS


def type_ok(v, t: str) -> bool:
    if t.endswith("?"):
        if v is None:
            return True
        t = t[:-1]
    if t == "str":
        return isinstance(v, str)
    if t == "int":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "num":
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)  # NaN, 무한대 제외
    if t == "bool":
        return isinstance(v, bool)
    if t == "dict":
        return isinstance(v, dict)
    if t == "list":
        return isinstance(v, list)
    if t == "datetime":
        return isinstance(v, str) and parse_dt(v) is not None
    if t == "date":
        if not isinstance(v, str):
            return False
        try:
            date.fromisoformat(v)
            return True
        except ValueError:
            return False
    return True


def parse_dt(v) -> datetime | None:
    """시각 글을 읽는다. 읽지 못하면 None. 시간대가 없는 시각은 비교에서 터지므로 형식 불완전으로 본다."""
    if not isinstance(v, str):
        return None
    try:
        d = datetime.fromisoformat(v)
    except ValueError:
        return None
    return d if d.tzinfo is not None else None


def check(source: str, payload) -> dict:
    """{'known': bool, 'problems': [...], 'warnings': [...]}. problems 가 있으면 형식 불완전."""
    out = {"known": known(source), "problems": [], "warnings": []}
    if not isinstance(payload, dict):
        out["problems"].append(f"payload 가 객체가 아님({type(payload).__name__})")
        return out
    sch = SCHEMAS.get(source)
    if not sch:
        return out
    for f, t in sch.get("required", {}).items():
        if f not in payload:
            out["problems"].append(f"필수 칸 없음: {f}")
        elif not type_ok(payload[f], t):
            out["problems"].append(f"필수 칸 타입 틀림: {f}({t} 기대, {type(payload[f]).__name__})")
    for f, t in sch.get("optional", {}).items():
        if f in payload and not type_ok(payload[f], t):
            out["warnings"].append(f"선택 칸 타입 틀림: {f}({t} 기대, {type(payload[f]).__name__})")
    for f, item in (sch.get("items") or {}).items():
        rows = payload.get(f)
        if not isinstance(rows, list):
            continue
        for i, r in enumerate(rows):
            if not isinstance(r, dict):
                out["problems"].append(f"{f}[{i}] 가 객체가 아님")
                continue
            for k, t in item.items():
                if not type_ok(r.get(k), t):
                    out["problems"].append(f"{f}[{i}].{k} 없음 또는 타입 틀림({t} 기대)")
    return out


def valid_items(rows, item: dict) -> list[dict]:
    """목록 칸에서 항목 스키마를 지키는 항목만(장부에 쌓인 지난 원문을 읽을 때 쓴다)."""
    if not isinstance(rows, list):
        return []
    return [r for r in rows if isinstance(r, dict) and all(type_ok(r.get(k), t) for k, t in item.items())]
