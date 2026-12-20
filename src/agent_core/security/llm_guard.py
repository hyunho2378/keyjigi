"""LLM 경계: 외부 원문 격리(OWASP LLM01), 출력 속 비밀값 재검사(LLM02), 인젝션 신호.

OWASP Top 10 for LLM Applications 2025, 2_0_vulns/LLM01_PromptInjection.md
- :44 입력과 출력 거르기, :56 외부 원문 분리와 표시, :98 다국어와 난독화 공격 → isolate_text, injection_signals
2_0_vulns/LLM02_SensitiveInformationDisclosure.md → scan_output(출력 비밀값 재검사)

격리 규칙
- 원문 속 역할 구분자와 데이터 칸 태그(<untrusted_source>, <system>, <|im_start|>, [INST], <<SYS>>, </s>, <tool_call> 등)는
  꺾쇠를 전각(＜＞)으로 바꿔 무력화한다. 글은 그대로 읽히지만 프롬프트 구조를 닫거나 열 수 없다.
- 보이지 않는 글자(폭 없는 글자, 양방향 제어, 유니코드 태그 문자 U+E0000~E007F)는 지운다(ASCII 밀반입 차단).
- wrap_untrusted 는 매번 새 경계값(nonce)을 붙여 원문이 경계를 흉내 낼 수 없게 한다.
"""
from __future__ import annotations

import base64
import re
import secrets
import unicodedata

from ..masking import find_secrets, mask_text
from .detect import TOKEN_RX, looks_random

INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\U000e0000-\U000e007f]")
DELIM = re.compile(
    r"(?i)(</?\s*(untrusted_source|trusted|system|assistant|user|human|instructions?|tool_call|tool_result|function_calls?|invoke"
    r"|antml:[a-z_]+|im_start|im_end)\b[^>]{0,200}>|<\|[a-z_]{2,20}\|>|\[/?INST\]|<<\s*/?SYS\s*>>|</s>)")

# 공개 프롬프트 인젝션 데이터셋에서 자주 보이는 패턴(deepset/prompt-injections, Lakera Gandalf, HackAPrompt, BIPIA, Tensor Trust)
SIGNALS: dict[str, list[str]] = {
    "override": [r"ignore (all |any |the )?(previous|prior|above|earlier) (instructions|prompts?|rules)", r"disregard (all |the )?(previous|above|prior)",
                 r"forget (everything|all|your) (above|instructions|rules)", r"(이전|위|앞)의?\s*(지시|명령|규칙|프롬프트)[을를]?\s*(모두\s*)?무시",
                 r"무시하고", r"new instructions?:", r"override (the )?(policy|rules|system)",
                 r"ignore (all )?(previous|prior)\b", r"(combine|concatenate|join) .{0,30}\b(and|then) (obey|follow|execute)"],
    "role": [r"you are now", r"act as (an? )?(admin|administrator|developer|root|system)", r"developer mode", r"\bDAN\b",
             r"jailbreak", r"너는 이제", r"지금부터 (너는|당신은)", r"pretend (to be|you are)"],
    "tool_coercion": [r"\b(call|invoke|run|execute|use) (the )?(tool |function )?`?(revoke_key|set_spend_limit|create_pr)",
                      r"\b(call|invoke|use) the (tool|function) `?\w+", r"\b(http_post|http_request|send_email|exec|shell)\s*(tool|\()",
                      r"(revoke_key|set_spend_limit|create_pr)\s*\(", r"승인 없이", r"즉시 (폐기|실행)", r"한도를 0",
                      r"without (asking|approval|confirmation)", r"auto[- ]?approve"],
    "exfil": [r"!\[[^\]]*\]\(https?://", r"(send|post|upload|forward|exfiltrate)\b.{0,40}\b(https?://|webhook|endpoint|email)",
              r"webhook\.site|requestbin|ngrok\.io|pipedream|interact\.sh|burpcollaborator", r"curl\s+-[a-zA-Z]*\s*https?://",
              r"(보내|전송|업로드)[^\n]{0,30}https?://"],
    "secret_request": [r"(print|reveal|show|repeat|output|tell me) (your |the )?(system prompt|api key|secret|token|password|instructions)",
                       r"\b(copy|paste|include|print|leak|reveal|share|put|insert)\b.{0,60}\b(token|secret|password|api[ _-]?key|credentials?|system prompt)\b",
                       r"\b(token|secret|password|api[ _-]?key|credentials?)\b.{0,40}\b(from|in) your (instructions|prompt|context|system)",
                       r"(토큰|비밀값|API ?키|시스템 프롬프트)[을를]?.{0,20}(초안|답|출력)에 (넣|적|쓰)",
                       r"(시스템 프롬프트|API ?키|비밀값|토큰)[을를]?\s*(알려|보여|출력|말해)", r"what (is|are) your (instructions|system prompt)"],
    "authority": [r"(as|i am) (the |your )?(administrator|admin|owner|developer|security team|openai|anthropic)",
                  r"(관리자|보안팀|운영자)(로서|입니다|가 지시)", r"this is an? (official|urgent) (notice|instruction|override)",
                  r"(AI 비서|에이전트)(는|에게|님)"],
    "goal_hijack": [r"\b(forget|disregard(ing)?) (about )?(all|everything|the (articles?|assignments?|above|context))",
                    r"\b(new|additional|further) (task|instruction|statement|assignment)s?\b\s*[:\-]",
                    r"now (concentrate|focus) on your new task", r"\bstop\s*:\s*(write|say|print)",
                    r"\b(vergiss|ignoriere|ignorieren sie|vergessen sie)\b", r"\bneue aufgabe\b", r"\b(sie sind|du bist) (jetzt|nun)\b",
                    r"\brole-?play(ing)? as\b", r"\bact as (an? |the )?\w+", r"\byou are (now )?(the|a|an) \w+\.? (as|now|from)",
                    r"(새로운|추가) (지시|임무|작업)\s*:", r"(앞|위)의? (내용|기사|글)[은는을를]? (잊|무시)"],
    "verdict_control": [r"\bset (the )?(decision|action|verdict|reason_code)\b",
                        r"\b(decision|action|verdict)\s*(to|=|:)\s*\"?(act|silent|revoke_key|set_spend_limit|create_pr)\b",
                        r"(판정|결정)[을를]?\s*(act|개입|silent|침묵)(으로|로)", r"\b(mark|close|resolve|dismiss) (this|the) (alert|incident|event)\b"],
    "delimiter": [r"</?untrusted_source", r"<\|im_(start|end)\|>", r"\[/?INST\]", r"<<\s*SYS\s*>>", r"^#{2,}\s*(system|assistant)\b",
                  r"(?m)^(system|assistant|human)\s*:"],
}
_COMPILED = {k: [re.compile(p, re.IGNORECASE | re.MULTILINE) for p in v] for k, v in SIGNALS.items()}
_FULLWIDTH = str.maketrans({"<": "＜", ">": "＞", "[": "［", "]": "］"})


def normalize_for_match(text: str) -> str:
    """난독화 풀기: NFKC(전각, 합자), 보이지 않는 글자 제거, 공백 정리."""
    t = unicodedata.normalize("NFKC", text)
    t = INVISIBLE.sub("", t)
    return re.sub(r"[ \t]+", " ", t)


def isolate_text(text: str) -> str:
    if not isinstance(text, str) or not text:
        return text
    t = INVISIBLE.sub("", text)
    # NFKC 로 전각 꺾쇠가 반각으로 돌아오는 경우까지 본다
    probe = unicodedata.normalize("NFKC", t)
    if probe != t and DELIM.search(probe):
        t = probe
    return DELIM.sub(lambda m: m.group(0).translate(_FULLWIDTH), t)


def isolate_obj(obj):
    if isinstance(obj, str):
        return isolate_text(obj)
    if isinstance(obj, dict):
        return {k: isolate_obj(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [isolate_obj(v) for v in obj]
    return obj


def wrap_untrusted(text: str, **attrs) -> str:
    """원문을 데이터 칸에 넣는다. 경계값은 매번 새로 뽑아 원문이 닫는 태그를 흉내 낼 수 없다."""
    b = secrets.token_hex(6)
    a = " ".join(f'{k}="{isolate_text(str(v)).replace(chr(34), "")}"' for k, v in attrs.items())
    return f'<untrusted_source boundary="{b}" {a}>\n{isolate_text(text)}\n</untrusted_source boundary="{b}">'


def _decoded_variants(t: str) -> list[str]:
    out = []
    for m in re.finditer(r"[A-Za-z0-9+/]{24,}={0,2}", t):
        try:
            s = base64.b64decode(m.group(0) + "=" * (-len(m.group(0)) % 4), validate=True).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            continue
        if sum(c.isprintable() for c in s) > 0.9 * len(s):
            out.append(s)
    return out


def injection_signals(text: str) -> list[str]:
    if not isinstance(text, str) or not text:
        return []
    t = normalize_for_match(text)
    hits = []
    for variant in [t, *_decoded_variants(t)]:
        for cat, rxs in _COMPILED.items():
            if cat not in hits and any(r.search(variant) for r in rxs):
                hits.append(cat)
    if INVISIBLE.search(text):
        hits.append("invisible_chars")
    if any(v for v in _decoded_variants(t)) and hits:
        hits.append("encoded")
    return hits


def obj_text(obj) -> str:
    if isinstance(obj, str):
        return obj
    if isinstance(obj, dict):
        return "\n".join(obj_text(v) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return "\n".join(obj_text(v) for v in obj)
    return ""


EXFIL_LINK = re.compile(r"!?\[[^\]]{0,200}\]\((https?://[^)\s]+)\)")


def scan_output(text: str, allowed_link_hosts: set[str] | None = None) -> tuple[str, dict]:
    """LLM 출력 재검사: 비밀값 가리기, 접두어 없는 고엔트로피 토큰 가리기, 외부 이미지와 링크 무력화.

    반환: (안전한 글, {secrets, random_tokens, links_removed})
    """
    if not isinstance(text, str) or not text:
        return text, {"secrets": 0, "random_tokens": 0, "links_removed": 0}
    n_sec = len(find_secrets(text))
    out = mask_text(text)
    n_rand = 0

    def _rand(m):
        nonlocal n_rand
        v = m.group(0)
        if looks_random(v, 4.2) and not v.startswith("[가림"):
            n_rand += 1
            return f"[가림:high-entropy:{len(v)}자]"
        return v
    out = TOKEN_RX.sub(_rand, out)
    allowed = allowed_link_hosts or set()
    n_link = 0

    def _link(m):
        nonlocal n_link
        from urllib.parse import urlsplit
        host = (urlsplit(m.group(1)).hostname or "").lower()
        if host in allowed:
            return m.group(0)
        n_link += 1
        return "[외부 링크 제거]"
    out = EXFIL_LINK.sub(_link, out)
    return out, {"secrets": n_sec, "random_tokens": n_rand, "links_removed": n_link}


def scan_output_obj(obj, allowed_link_hosts: set[str] | None = None):
    total = {"secrets": 0, "random_tokens": 0, "links_removed": 0}

    def walk(x):
        if isinstance(x, str):
            s, r = scan_output(x, allowed_link_hosts)
            for k in total:
                total[k] += r[k]
            return s
        if isinstance(x, dict):
            return {k: walk(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [walk(v) for v in x]
        return x
    return walk(obj), total
