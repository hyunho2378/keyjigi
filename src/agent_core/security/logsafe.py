"""로그 주입 막기: 감사 로그와 콘솔 로그에 들어가는 외부 글에서 줄바꿈, ANSI 제어열, 양방향 제어 글자를 지운다.

- ANSI CSI 와 OSC 제어열(ESC [ ... , ESC ] ... BEL)은 통째로 지운다. 터미널 화면 지우기, 색 바꾸기, 창 제목 바꾸기를 막는다
- 나머지 C0, C1 제어 글자와 DEL 은 보이는 표기(\\n, \\x1b 등)로 바꾼다. 가짜 로그 줄을 끼워 넣지 못한다
- 양방향 제어(U+202A~U+202E, U+2066~U+2069)는 지운다. 글 순서를 뒤집어 보이게 하는 속임수를 막는다
"""
from __future__ import annotations

import logging
import re

ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(\x07|\x1b\\)|\x1b[@-Z\\-_]|\x9b[0-?]*[ -/]*[@-~]")
CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
BIDI = re.compile("[\u202a-\u202e\u2066-\u2069\u200e\u200f]")
_NAMED = {"\n": "\\n", "\r": "\\r", "\t": "\\t"}


def clean(s, limit: int = 2000) -> str:
    if not isinstance(s, str):
        s = str(s)
    s = ANSI.sub("", s)
    s = BIDI.sub("", s)
    s = CTRL.sub(lambda m: _NAMED.get(m.group(0), f"\\x{ord(m.group(0)):02x}"), s)
    return s[:limit]


def clean_obj(obj, limit: int = 2000):
    if isinstance(obj, str):
        return clean(obj, limit)
    if isinstance(obj, dict):
        return {clean(str(k), 200): clean_obj(v, limit) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean_obj(v, limit) for v in obj]
    return obj


def has_control(s: str) -> bool:
    return bool(isinstance(s, str) and (CTRL.search(s) or BIDI.search(s)))


class LogSanitizer(logging.Filter):
    """로그 레코드의 글과 인자를 clean 으로 바꾼다(콘솔 로그 주입 차단)."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = clean(record.msg, 10000)
        if isinstance(record.args, tuple):
            record.args = tuple(clean(a, 2000) if isinstance(a, str) else a for a in record.args)
        return True


def install_log_sanitizer() -> None:
    f = LogSanitizer()
    for h in logging.getLogger().handlers:
        if not any(isinstance(x, LogSanitizer) for x in h.filters):
            h.addFilter(f)
