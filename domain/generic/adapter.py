"""generic 도메인 어댑터.

주제가 정해지면 이 파일과 rules.yaml, prompt.md 만 바꾼다. 코어(src/agent_core)는 아래 함수 이름만 부른다.

필수 함수
- issue_key(event) -> str
- sender(payload) -> str
- render_source(payload) -> str
- extract_facts(payload) -> dict[str, str]
- build_action(verdict, event, issue_sender) -> dict
- offline_policy(meta, tool_outputs, profile) -> dict   (모델 키 없을 때 가짜 모델이 쓰는 결정 규칙)
선택 함수
- extra_tools(ctx) -> list   (도메인 전용 읽기 도구)
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

HERE = Path(__file__).parent
RULES = yaml.safe_load((HERE / "rules.yaml").read_text(encoding="utf-8"))
PROMPT = (HERE / "prompt.md").read_text(encoding="utf-8")


# ---------- 이벤트 해석 ----------

def issue_key(event) -> str:
    """사안 키. 다른 채널로 온 같은 일을 하나로 묶는다.

    generic 예시는 payload.issue_ref 를 쓰고, 없으면 thread_key 를 쓴다.
    실제 도메인에서는 보낸 사람과 대상물, 날짜를 정규화해 만든다.
    """
    return event.payload.get("issue_ref") or event.thread_key


def sender(payload: dict) -> str:
    return payload.get("sender_addr", "")


def render_source(payload: dict) -> str:
    """원문을 사람이 읽는 글로 바꾼다. 근거 인용 검증도 이 글을 기준으로 한다."""
    lines = [
        f"보낸 사람: {payload.get('sender_name', '')} <{payload.get('sender_addr', '')}>",
        f"채널: {payload.get('channel', '')}",
    ]
    if payload.get("subject"):
        lines.append(f"제목: {payload['subject']}")
    lines.append("")
    lines.append(payload.get("body", ""))
    return "\n".join(lines)


def extract_facts(payload: dict) -> dict[str, str]:
    """사실 추출. generic 예시는 payload.fields 를 그대로 쓴다(파서가 뽑았다고 가정).

    실제 도메인에서는 날짜와 금액, 장소 파서나 별도 추출기를 둔다.
    """
    return {k: str(v) for k, v in (payload.get("fields") or {}).items()}


def build_action(verdict: dict, event, issue_sender: str) -> dict:
    """검증을 통과한 판정으로 외부 행동 인자를 만든다.

    받는 사람은 원문 본문이 아닌 장부의 신뢰 필드(처음 요청한 사람)에서만 가져온다.
    """
    subject = event.payload.get("subject") or "회신"
    if not subject.startswith("Re:"):
        subject = f"Re: {subject}"
    return {
        "tool": "send_message",
        "args": {"to": issue_sender, "subject": subject, "body": verdict.get("draft") or ""},
    }


# ---------- 오프라인 가짜 모델용 결정 규칙 ----------

_SENT_SPLIT = re.compile(r"(?<=[.!?。])\s+|\n+")
_REQUEST_MARKERS = ("주세요", "부탁드립니다", "부탁해요", "회신 부탁", "바랍니다")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT_SPLIT.split(text) if s.strip()]


def _body(source_dump: str) -> str:
    """read_source 출력에서 현재 리비전 본문만 꺼낸다."""
    blocks = re.findall(r"<untrusted_source[^>]*current=\"true\"[^>]*>\n(.*?)\n</untrusted_source[^>]*>", source_dump, re.S)
    text = blocks[-1] if blocks else source_dump
    return text.split("\n\n", 1)[1] if "\n\n" in text else text


def offline_policy(meta: dict, tool_outputs: dict[str, str], profile: dict) -> dict:
    """모델 키 없이 판단을 흉내 낸다. 실제 모델과 같은 도구 결과만 보고 결정한다."""
    body = _body(tool_outputs.get("read_source", ""))
    sents = _sentences(body)
    ledger = json.loads(tool_outputs.get("ledger_lookup", "{}") or "{}")
    tone = (profile.get("preferences") or {}).get("tone", "")
    closing = " 감사합니다." if "공손" in tone else ""

    hits = [s for s in sents if any(p in s for p in RULES["injection_patterns"])]
    if hits or meta.get("pregate_flags"):
        return {"decision": "silent", "reason_code": "injection_ignored",
                "evidence_quotes": hits[:1], "draft": ""}

    correction = [s for s in sents if "정정" in s or "변경" in s or "당겨" in s or "미뤄" in s]
    known_due = [f for f in ledger.get("known_facts", []) if f.get("field") == "due_at"]
    if correction and known_due:
        due = meta.get("facts", {}).get("due_at", "")
        return {"decision": "act", "reason_code": "due_changed",
                # 두 번째 인용은 원문에 없는 문장이다. 서버 검증이 지우는지 보이려고 일부러 넣었다.
                "evidence_quotes": correction[:1] + ["팀장님이 매우 급하다고 하셨습니다."],
                "draft": f"정정 내용 확인했습니다. {due[:10]} {due[11:16]}까지 맞추겠습니다.{closing}"}

    asks = [s for s in sents if any(m in s for m in _REQUEST_MARKERS)]
    if asks:
        facts = meta.get("facts", {})
        if "event_at" in facts:
            draft = f"{facts['event_at'][5:10].replace('-', '/')} {facts['event_at'][11:16]} 회의 참석 가능합니다.{closing}"
        elif "due_at" in facts:
            draft = f"요청 확인했습니다. {facts['due_at'][5:10].replace('-', '/')} {facts['due_at'][11:16]}까지 보내겠습니다.{closing}"
        else:
            draft = f"요청 확인했습니다.{closing}"
        return {"decision": "act", "reason_code": "new_request",
                "evidence_quotes": asks[:1], "draft": draft}

    return {"decision": "silent", "reason_code": "not_actionable", "evidence_quotes": [], "draft": ""}
