"""비밀값 후보 판별 보조: 엔트로피, 가짜 값 거르기, 가린 표기.

출처(코드를 읽고 파이썬으로 새로 썼다):
- shannon_entropy: gitleaks detect/utils.go:117 shannonEntropy(MIT)
- is_sequential, is_templated, is_placeholder: detect-secrets filters/heuristic.py:12, :143(Apache-2.0)
- censor: ggshield core/filter.py:112 censor_string(MIT). 앞과 뒤 1/6 만 보이고 최대 4글자
"""
from __future__ import annotations

import hashlib
import math
import re
import string
from collections import Counter

_SEQUENCES = (
    string.ascii_uppercase * 2 + string.digits + "+/",
    string.digits + string.ascii_uppercase * 2 + "+/",
    (string.digits + string.ascii_uppercase) * 2,
    string.digits * 2,
    string.hexdigits.upper() * 2,
    string.ascii_uppercase + "=/",
)
_PLACEHOLDER = re.compile(r"(?i)(example|sample|dummy|placeholder|your[_-]?(api[_-]?)?key|xxxx|changeme|redacted|~fake~|test[_-]?key)")
MAX_CENSOR = 4
TOKEN_RX = re.compile(r"[A-Za-z0-9_\-+/=]{24,}")


def shannon_entropy(data: str) -> float:
    if not data:
        return 0.0
    n = len(data)
    return -sum(c / n * math.log2(c / n) for c in Counter(data).values())


def is_sequential(value: str) -> bool:
    up = value.upper()
    return any(up in s for s in _SEQUENCES)


def is_templated(value: str) -> bool:
    if len(value) < 2:
        return True
    return (value[0], value[-1]) in (("{", "}"), ("<", ">")) or value.startswith("${") or value.startswith("$")


def is_placeholder(value: str) -> bool:
    return bool(_PLACEHOLDER.search(value)) or len(set(value)) <= 3


def looks_random(value: str, min_entropy: float = 3.5) -> bool:
    """접두어 없는 고엔트로피 토큰. 가짜 값과 순서 문자열과 틀 값은 뺀다."""
    if is_sequential(value) or is_templated(value) or is_placeholder(value):
        return False
    if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value):
        return False  # git 커밋, SHA256 지문은 비밀값이 아니다
    if "/" in value or not (re.search(r"[a-z]", value) and re.search(r"[A-Z]", value) and re.search(r"\d", value)):
        return False  # 경로, 소문자 이름표(slug)는 비밀값이 아니다. 섞인 대소문자와 숫자가 함께 있어야 한다
    return shannon_entropy(value) >= min_entropy


def censor(text: str) -> str:
    n = len(text)
    if n <= 2:
        return "*" * n
    if n == 3:
        return "**" + text[2]
    k = min(math.ceil(n / 6), MAX_CENSOR)
    return text[:k] + "*" * (n - 2 * k) + text[n - k:]


def fingerprint(value: str | bytes | bytearray) -> str:
    b = value.encode() if isinstance(value, str) else bytes(value)
    return hashlib.sha256(b).hexdigest()
