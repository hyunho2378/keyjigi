"""8차 키 대조 일반화: 원문에서 비밀값 후보를 모두 뽑고 키 목록과 대조한다.

제공사 정규식에 기대지 않는다. 후보는 구조(JSON 칸, PEM 블록, base64 덩어리, 이름=값 대입, 액세스 키 ID와 비밀 키 쌍)와
엔트로피로 뽑는다. 후보마다 sha256 과 끝 4자리만 남기고 원문 값은 버린다(장부와 모델에 원문이 가지 않게).

대조는 키 목록의 지문(fingerprint_sha256, fingerprints), 식별자 칸(액세스 키 ID, client_id, client_email, private_key_id,
role_arn 등 값의 sha256), 끝 4자리 순서로 한다. 대조 결과는 4가지로 나눈다.
- matched: 내 키 목록의 키 1개와 맞음
- no_match: 쓸 수 있는 후보(가리지 않은 값)가 있고 키 목록에 비교할 지문이나 끝 4자리가 있는데 맞는 키가 없음(진짜 실패)
- unmatchable: 값이 가려졌거나 잘려 비교할 수 없음(가림 표시, 가운데 생략, 끝 4자리 없음)
- no_candidates: 원문에 비밀값 후보가 없음
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import math
import re
from collections import Counter

FAKE_MARK = "~FAKE~"
MIN_LEN = 16          # 엔트로피 후보 최소 길이
MIN_ENTROPY = 3.0     # 엔트로피 후보 최소 값(문자 단위 섀넌 엔트로피, 비트)
MAX_DEPTH = 4         # JSON 과 base64 를 풀어 들어가는 최대 깊이
MAX_CANDIDATES = 40

PEM = re.compile(r"-----BEGIN ([A-Z0-9 ]{0,40}?)-----(.+?)-----END \1-----", re.S)
ACCESS_ID = re.compile(r"(?<![A-Z0-9])((AKIA|ASIA|ABIA|ACCA)[A-Z0-9]{16})(?![A-Z0-9])")  # 클라우드 액세스 키 ID 구조(접두 4자 + 16자)
B64 = re.compile(r"[A-Za-z0-9+/_-]{24,}={0,2}")
ASSIGN = re.compile(r"""([A-Za-z_][A-Za-z0-9_.\-]{1,60})\s*[:=]\s*["']?([^\s"',;}{\]]{8,})""")
SPLIT = re.compile(r"""[\s"'`,;(){}\[\]<>|]+""")
MASKED = re.compile(r"\[?REDACTED\]?|<redacted>|\*{3,}|•{3,}|…|\.\.\.|x{6,}|X{6,}|\[가림", re.I)
SECRET_NAMES = re.compile(r"key|secret|token|passw|credential|private|auth|session", re.I)
ID_NAMES = re.compile(r"(^|_)(id|email|arn|client_id|access_key_id|private_key_id|account)$|[a-z](Id|Arn)$|^(AccessKeyId|Arn)$")
ASSUMED = re.compile(r"arn:aws:sts::(\d{12}):assumed-role/([\w+=,.@-]+)/")  # 임시 세션 ARN 에서 역할 ARN 을 얻는다
HEXISH = re.compile(r"^[0-9a-f]{40}$|^[0-9a-f]{64}$")  # 커밋 해시와 지문 자체는 후보가 아니다


def entropy(s: str) -> float:
    c = Counter(s)
    return round(-sum(n / len(s) * math.log2(n / len(s)) for n in c.values()), 2) if s else 0.0


def sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _printable(b: bytes) -> str | None:
    try:
        t = b.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if not t or sum(ch.isprintable() or ch in "\n\r\t" for ch in t) < len(t) * 0.95:
        return None
    return t


def _b64decode(tok: str) -> str | None:
    t = tok.strip()
    if len(t) < 24:
        return None
    fns = []
    if not re.search(r"[-_]", t):
        fns.append(base64.b64decode)
    if not re.search(r"[+/]", t):
        fns.append(base64.urlsafe_b64decode)
    for fn in fns:
        try:
            raw = fn(t + "=" * (-len(t) % 4))
        except (binascii.Error, ValueError):
            continue
        txt = _printable(raw)
        if txt and len(txt) >= 12:
            return txt
    return None


def _json_values(obj, path=""):
    """JSON 안의 (칸 경로, 글 값) 쌍."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _json_values(v, f"{path}.{k}" if path else str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _json_values(v, f"{path}[{i}]")
    elif isinstance(obj, str):
        yield path, obj


def _try_json(text: str):
    t = text.strip()
    if not t or t[0] not in "{[":
        i = t.find("{")
        if i < 0:
            return None
        t = t[i:t.rfind("}") + 1]
    try:
        return json.loads(t)
    except (ValueError, TypeError):
        return None


def structure_kind(obj) -> str | None:
    """JSON 구조로 정한 비밀값 종류. 칸 이름만 본다(제공사 이름은 보지 않는다)."""
    if not isinstance(obj, dict):
        return None
    flat = {k.lower() for k in obj}
    if "private_key" in flat and ("client_email" in flat or obj.get("type") == "service_account"):
        return "service_account"
    for v in obj.values():
        if isinstance(v, dict) and "client_secret" in {k.lower() for k in v}:
            return "oauth_client_secret"
    if "client_secret" in flat:
        return "oauth_client_secret"
    if any("secret_access_key" in k or k == "secretaccesskey" for k in flat):
        return "sts_session" if any("session_token" in k or k == "sessiontoken" for k in flat) else "cloud_access_key"
    return None


class _Bag:
    def __init__(self):
        self.items: dict[str, dict] = {}
        self.partial: list[dict] = []
        self.masked = 0
        self.kinds: list[str] = []
        self.expirations: list[str] = []

    def add(self, value: str, how: str, *, ident: bool = False, kind: str | None = None, keep: bool = False):
        v = value if keep else value.strip().strip("'\"`")
        if not v or len(v) < 8:
            return
        if MASKED.search(v):
            self.mask(v, how, kind)
            return
        if v in self.items or len(self.items) >= MAX_CANDIDATES:
            return
        self.items[v] = {"sha256": sha(v), "last4": v[-4:], "len": len(v), "entropy": entropy(v), "how": how,
                         "ident": ident, **({"kind": kind} if kind else {})}


def _bag_mask(self, v: str, how: str, kind: str | None):
    """가린 값: 쓸 수 있는 값이 아니다. 가림 표시 뒤에 끝 4자리가 보이면 끝 4자리만 대조용으로 남긴다."""
    self.masked += 1
    tail = re.split(r"\[?REDACTED\]?|<redacted>|\*{3,}|•{3,}|…|\.\.\.|x{6,}|X{6,}|\[가림", v, flags=re.I)[-1].strip("-_ ]")
    if len(tail) >= 4 and re.fullmatch(r"[A-Za-z0-9_\-]+", tail[-4:]):
        self.partial.append({"last4": tail[-4:], "partial": True, "how": f"{how}:masked", **({"kind": kind} if kind else {})})


_Bag.mask = _bag_mask


def _pem_variants(bag: _Bag, block: str, header: str, how: str, kind: str | None):
    norm = block.replace("\\n", "\n").strip()
    body = re.sub(r"\s+", "", PEM.match(norm).group(2)) if PEM.match(norm) else ""
    bag.add(norm, f"{how}:pem", kind=kind)
    bag.add(norm + "\n", f"{how}:pem_nl", kind=kind, keep=True)
    if body:
        bag.add(body, f"{how}:pem_body", kind=kind)


def _walk(text: str, bag: _Bag, how: str, depth: int, kind: str | None = None):
    if depth > MAX_DEPTH or not text:
        return
    text = text.replace(FAKE_MARK, "")
    obj = _try_json(text)
    if isinstance(obj, (dict, list)):
        k = structure_kind(obj) or kind
        if k:
            bag.kinds.append(k)
        if isinstance(obj, dict) and k:  # 구조로 종류가 정해진 덩어리(서비스 계정 JSON 등)만 통째 값도 후보로 둔다
            whole = text.strip()
            bag.add(whole, f"{how}:json_raw", kind=k)
            bag.add(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False), f"{how}:json_canon", kind=k)
            bag.add(json.dumps(obj, ensure_ascii=False), f"{how}:json", kind=k)
        for path, v in _json_values(obj):
            leaf = path.split(".")[-1].split("[")[0]
            if "expir" in leaf.lower():
                bag.expirations.append(v)
            if ID_NAMES.search(leaf) and "secret" not in leaf.lower() and "token" not in leaf.lower():
                if len(v) >= 12 and " " not in v:
                    bag.add(v, f"{how}:{leaf}", ident=True, kind=k)
                    for m in ASSUMED.finditer(v):
                        bag.add(f"arn:aws:iam::{m.group(1)}:role/{m.group(2)}", f"{how}:role_arn", ident=True, kind="sts_session")
                continue
            if SECRET_NAMES.search(leaf):
                _scalar(v, bag, f"{how}:{leaf}", depth + 1, k, named=True)
            else:
                _walk(v, bag, f"{how}:{leaf}", depth + 1, k)
        return
    _scalar(text, bag, how, depth, kind)


def _scalar(text: str, bag: _Bag, how: str, depth: int, kind: str | None, named: bool = False):
    text = text.replace(FAKE_MARK, "")
    t = text.replace("\\n", "\n")
    for m in ASSUMED.finditer(t):  # 세션을 받은 역할(키 목록의 role_arn 과 대조)
        bag.add(f"arn:aws:iam::{m.group(1)}:role/{m.group(2)}", f"{how}:role_arn", ident=True, kind="sts_session")
    for m in PEM.finditer(t):
        _pem_variants(bag, m.group(0), m.group(1), how, kind)
    t2 = PEM.sub(" ", t)
    if named and t2.strip() and not SPLIT.search(t2.strip()):
        tok = t2.strip()
        if MASKED.search(tok):
            bag.mask(tok, how, kind)
        elif len(tok) >= 8:
            sub = _b64decode(tok)
            if sub and depth < MAX_DEPTH and (_try_json(sub) is not None or PEM.search(sub.replace("\\n", "\n"))):
                bag.add(tok, f"{how}:b64src", kind=kind)
                _walk(sub, bag, f"{how}:b64", depth + 1, kind)
            elif (len(tok) >= MIN_LEN and entropy(tok) >= MIN_ENTROPY and not _not_secret_shape(tok)
                  and any(ch.isdigit() for ch in tok) and any(ch.isalpha() for ch in tok)):
                bag.add(tok, how, kind=kind)
        return
    # 액세스 키 ID와 비밀 키 쌍(ID는 식별자, 짝 비밀 키는 40자 안팎 고엔트로피 값)
    for m in ACCESS_ID.finditer(t2):
        bag.add(m.group(1), f"{how}:access_key_id", ident=True, kind="sts_session" if m.group(2) == "ASIA" else "cloud_access_key")
        bag.kinds.append("sts_session" if m.group(2) == "ASIA" else "cloud_access_key")
    for m in ASSIGN.finditer(t2):
        name, val = m.group(1), m.group(2)
        if "expir" in name.lower():
            bag.expirations.append(val)
        if SECRET_NAMES.search(name) and not ACCESS_ID.fullmatch(val):
            if MASKED.search(val):
                bag.mask(val, f"{how}:{name}", kind)
                continue
            sub = _b64decode(val)
            if sub and depth < MAX_DEPTH and (_try_json(sub) is not None or PEM.search(sub.replace("\\n", "\n"))):
                bag.add(val, f"{how}:{name}:b64src", kind=kind)
                _walk(sub, bag, f"{how}:{name}:b64", depth + 1, kind)
            elif len(val) >= 12 and entropy(val) >= 2.5 and not _not_secret_shape(val):
                k = kind
                if "session" in name.lower():
                    k = "sts_session"
                bag.add(val, f"{how}:{name}", kind=k)
    # 엔트로피 덩어리(이름 없는 값), base64 를 풀어 한 번 더 본다
    for tok in SPLIT.split(t2):
        if len(tok) >= 8 and MASKED.search(tok):  # 끝을 생략한 값(...)도 가린 값이다(점을 떼기 전에 본다)
            bag.mask(tok, how, kind)
            continue
        tok = tok.strip(".:=")
        if "=" in tok and not tok.endswith("="):
            tok = tok.split("=", 1)[1]
        if len(tok) < MIN_LEN or HEXISH.match(tok.lower()) or _not_secret_shape(tok):
            continue
        if MASKED.search(tok):
            bag.mask(tok, how, kind)
            continue
        sub = _b64decode(tok) if B64.fullmatch(tok) else None
        if sub and depth < MAX_DEPTH and (_try_json(sub) is not None or PEM.search(sub.replace("\\n", "\n"))
                                          or SPLIT.search(sub) or ACCESS_ID.search(sub) or _nested_b64(sub)):
            bag.add(tok, f"{how}:b64src", kind=kind)
            _walk(sub, bag, f"{how}:b64", depth + 1, kind)
            continue
        if entropy(tok) >= MIN_ENTROPY and sum(c.isalpha() for c in tok) >= 4 and sum(c.isdigit() for c in tok) >= 1:
            bag.add(tok, f"{how}:token", kind=kind)


def _not_secret_shape(tok: str) -> bool:
    """주소, ARN, 메일 주소, 파일 경로는 비밀값 모양이 아니다."""
    t = tok.lower()
    return (t.startswith(("http://", "https://", "arn:", "s3://", "gs://")) or "://" in t or "@" in t
            or (t.count("/") >= 2 and "." in t.rsplit("/", 1)[-1] and not t.endswith("=")))


def _nested_b64(sub: str) -> bool:
    t = sub.strip()
    return bool(B64.fullmatch(t)) and _b64decode(t) is not None


def token_kind(tok_prefix: str) -> str | None:
    """키 앞부분의 구획 이름으로 정한 종류(admin, proj 구획). 제공사 이름은 보지 않는다."""
    segs = [s.lower() for s in re.split(r"[-_]", tok_prefix)[:4]]
    if any(s.startswith("admin") for s in segs):
        return "admin_key"
    if any(s in ("proj", "project", "svcacct", "svc") for s in segs):
        return "project_key"
    return None


def extract(text: str) -> dict:
    """원문 글에서 비밀값 후보를 뽑는다. 돌려주는 값에는 원문 값이 없다(sha256, 끝 4자리, 길이, 엔트로피, 뽑은 방법)."""
    bag = _Bag()
    if isinstance(text, str) and text:
        _walk(text, bag, "raw", 0)
    cands = []
    raw = list(bag.items)
    for v, c in bag.items.items():
        if not c.get("kind") and not c["ident"]:
            k = token_kind(v)
            if k:
                c["kind"] = k
        cands.append(c)
    kinds = [c["kind"] for c in cands if c.get("kind")] + bag.kinds
    seen4 = {c["last4"] for c in cands}
    cands += [c for c in bag.partial if c["last4"] not in seen4]
    raw += [None] * (len(cands) - len(raw))
    return {"candidates": cands, "masked": bag.masked, "kind": Counter(kinds).most_common(1)[0][0] if kinds else None,
            "expires_at": bag.expirations[0] if bag.expirations else None, "_raw": raw}


def primary(found: dict) -> str | None:
    """구조가 있는 비밀값의 대표 원문 값: 이름이 비밀값인 칸(private_key, client_secret, secret_access_key)의 값,
    없으면 가장 엔트로피가 높은 비밀값 후보."""
    pairs = [(v, c) for v, c in zip(found.get("_raw") or [], found.get("candidates") or []) if v and not c.get("ident")
             and "json_" not in c["how"] and not c["how"].endswith("pem_nl")]
    if not pairs:
        return None
    named = [(v, c) for v, c in pairs if re.search(r"private_key:pem$|secret|session_token|token$", c["how"], re.I)]
    pool = named or pairs
    return max(pool, key=lambda vc: (vc[1]["entropy"], vc[1]["len"]))[0]


STRUCT_KINDS = {"service_account", "oauth_client_secret", "cloud_access_key", "sts_session"}
STRONG = (":pem", ":b64", ":access_key_id", "json_raw", "json_canon")


def strong(c: dict) -> bool:
    """비밀값 칸이 아닌 글에서 뽑은 후보 중 구조로 뽑은 것(PEM, base64 를 푼 값, 액세스 키 ID, 서비스 계정 같은 구조,
    비밀값 이름이 붙은 값). 식별자 이름(key_id, *_id, email)이 붙은 값과 이름 없는 엔트로피 덩어리는 넣지 않는다."""
    h = c.get("how", "")
    if any(x in h for x in STRONG) or c.get("kind") in STRUCT_KINDS:
        return True
    name = h.split(":")[-1]
    return (not c.get("ident") and not h.endswith(":token") and h.count(":") >= 1 and SECRET_NAMES.search(name) is not None
            and not ID_NAMES.search(name) and not name.lower().endswith(("_id", "id", "name", "masked", "last4", "type")))


def extract_payload(p: dict, fields=None) -> dict:
    """payload 의 글 칸(중첩 포함)에서 후보를 뽑는다. 지문과 해시 칸은 건너뛴다."""
    skip = {"fingerprint_sha256", "content_sha256", "commit", "sha", "secret_masked", "secret_last4", "secret_candidates"}
    out = {"candidates": [], "masked": 0, "kind": None, "expires_at": None, "_raw": []}
    seen = set()
    for k, v in (p.items() if isinstance(p, dict) else []):
        if k in skip or (fields and k not in fields):
            continue
        texts = [v] if isinstance(v, str) else [json.dumps(v, ensure_ascii=False)] if isinstance(v, (dict, list)) else []
        for t in texts:
            r = extract(t)
            out["masked"] += r["masked"]
            out["kind"] = out["kind"] or r["kind"]
            out["expires_at"] = out["expires_at"] or r["expires_at"]
            for v, c in zip(r["_raw"], r["candidates"]):
                ident = c.get("sha256") or c["how"] + c["last4"]
                if ident not in seen and strong(c):
                    seen.add(ident)
                    c["field"] = k
                    out["candidates"].append(c)
                    out["_raw"].append(v)
    return out


# ---------- 키 목록 대조 ----------

ID_FIELDS_SKIP = {"key_id", "provider", "project", "status", "created_at", "revoked_at", "fingerprint_sha256", "fingerprints",
                  "last4", "kind", "key_kind", "billing", "region", "scope", "deployment", "note", "description", "used_by",
                  "locations", "restrictions", "expires_at"}


def inventory_ids(k: dict) -> set[str]:
    """키 목록 항목의 식별자 값(액세스 키 ID, client_id, client_email, private_key_id, role_arn 등)의 sha256."""
    out = set()
    for f, v in k.items():
        if f in ID_FIELDS_SKIP or not isinstance(v, str):
            continue
        if " " not in v and (len(v) >= 16 or (len(v) >= 12 and (any(ch.isdigit() for ch in v) or "@" in v or ":" in v))):
            out.add(sha(v))
    return out


def inventory_fps(k: dict) -> set[str]:
    fps = {str(k.get("fingerprint_sha256") or "").lower()} | {str(x).lower() for x in (k.get("fingerprints") or []) if isinstance(x, str)}
    return {f for f in fps if len(f) == 64}


def inventory_last4s(k: dict) -> set[str]:
    out = {k["last4"]} if isinstance(k.get("last4"), str) and len(k["last4"]) == 4 else set()
    for f in ("last4s", "id_last4"):
        for x in (k.get(f) or []) if isinstance(k.get(f), list) else [k.get(f)] if isinstance(k.get(f), str) else []:
            if isinstance(x, str) and len(x) == 4:
                out.add(x)
    return out


def match(cands: list[dict], inv_keys: dict, *, provider: str | None = None, masked: int = 0) -> dict:
    """후보와 키 목록 대조. {status, key_id, via, usable}."""
    usable = [c for c in cands if isinstance(c, dict) and c.get("sha256")]
    partial = [c for c in cands if isinstance(c, dict) and c.get("partial")]
    shas = {c["sha256"] for c in usable}
    hits = [kid for kid, k in inv_keys.items() if inventory_fps(k) & shas]
    if len(set(hits)) == 1:
        return {"status": "matched", "key_id": hits[0], "via": "fingerprint", "usable": len(usable)}
    hits = [kid for kid, k in inv_keys.items() if inventory_ids(k) & {c["sha256"] for c in usable if c.get("ident")}]
    if len(set(hits)) == 1:
        # 식별자(액세스 키 ID, client_id, 역할 ARN)만 드러나고 짝 비밀값이 없으면 쓸 수 있는 자격 증명이 아니다
        only_id = not [c for c in usable if not c.get("ident")] and not partial
        return {"status": "identifier_only" if only_id else "matched", "key_id": hits[0], "via": "identifier", "usable": len(usable)}
    l4 = {c["last4"] for c in usable if c.get("len", 0) >= 12} | {c["last4"] for c in partial}
    hits = [kid for kid, k in inv_keys.items() if inventory_last4s(k) & l4]
    if len(set(hits)) > 1 and provider:
        hits = [h for h in hits if inv_keys[h].get("provider") == provider] or hits
    if len(set(hits)) == 1:
        return {"status": "matched", "key_id": hits[0], "via": "last4", "usable": len(usable)}
    comparable = any(inventory_fps(k) or inventory_last4s(k) for k in inv_keys.values())
    secretish = [c for c in usable if not c.get("ident")]
    if len(set(hits)) > 1:
        return {"status": "ambiguous", "key_id": None, "via": "last4", "usable": len(usable), "hits": sorted(set(hits))}
    if secretish and comparable:
        return {"status": "no_match", "key_id": None, "via": None, "usable": len(usable)}
    if masked or partial or (usable and not secretish):
        return {"status": "unmatchable", "key_id": None, "via": None, "usable": len(usable)}
    return {"status": "no_candidates", "key_id": None, "via": None, "usable": 0}


# ---------- 키 종류별 위험 가중치와 대응 절차 ----------

KIND_KO = {"admin_key": "조직 관리자 키", "service_account": "서비스 계정 키", "oauth_client_secret": "OAuth 클라이언트 시크릿",
           "cloud_access_key": "클라우드 장기 액세스 키", "sts_session": "임시 보안 자격 증명(STS 세션)",
           "project_key": "프로젝트 키", "api_key": "일반 API 키", "restricted_public_key": "제한된 공개 키"}

# 가중치: 키가 남의 손에 갔을 때 닿는 범위. 4 조직 전체(키 발급, 사용자, 결제), 3 클라우드 자원 전체, 2 한 프로젝트, 1 앱과 API 제한 안
KIND_WEIGHT = {"admin_key": 4, "service_account": 3, "cloud_access_key": 3, "oauth_client_secret": 3, "sts_session": 2,
               "project_key": 2, "api_key": 2, "restricted_public_key": 1}

# 대응: 폐기(revoke), 교체(rotate), 범위 축소(narrow). 단계마다 공식 문서
KIND_STEPS = {
    "admin_key": {"response": "폐기 뒤 조직 감사", "steps": [
        "관리자 키 목록에서 이 키를 바로 삭제한다(관리자 키는 다른 키를 만들고 지울 수 있어 이중 키 기간을 두지 않는다).",
        "관리자 키가 만든 API 키와 초대한 사용자 그리고 바꾼 조직 설정과 결제 설정을 감사 기록에서 찾아 되돌린다.",
        "새 관리자 키가 꼭 필요할 때만 발급하고 보관은 비밀 관리 도구에만 둔다.",
    ], "docs": ["https://platform.openai.com/docs/api-reference/admin-api-keys",
                "https://docs.claude.com/en/api/administration-api"]},
    "service_account": {"response": "키 삭제와 새 키 발급", "steps": [
        "새 서비스 계정 키를 만들고 사용처에 넣은 뒤 동작을 확인한다(gcloud iam service-accounts keys create).",
        "옛 키를 사용 중지(disable)한 뒤 삭제한다(gcloud iam service-accounts keys delete KEY_ID). 키 ID는 private_key_id 끝 4자리로 찾는다.",
        "옛 키로 이미 발급된 단기 토큰은 키 삭제로 끊기지 않는다. 남용 흔적이 있으면 서비스 계정을 사용 중지하고 토큰 생성자 역할을 거둔다.",
        "서비스 계정 역할을 꼭 필요한 범위로 줄이고 가능하면 키 없는 인증(워크로드 아이덴티티 제휴)으로 옮긴다.",
    ], "docs": ["https://cloud.google.com/iam/docs/keys-create-delete",
                "https://cloud.google.com/iam/docs/keys-disable-enable",
                "https://cloud.google.com/docs/security/compromised-credentials"]},
    "oauth_client_secret": {"response": "시크릿 재발급", "steps": [
        "Google Auth Platform의 Clients 화면에서 이 클라이언트에 새 시크릿을 추가한다.",
        "앱 설정의 client_secret 을 새 값으로 바꾸고 로그인 흐름이 되는지 확인한다.",
        "옛 시크릿을 사용 중지한 뒤 삭제한다. 옛 시크릿으로 받은 리프레시 토큰이 의심되면 사용자 토큰도 거둔다.",
    ], "docs": ["https://support.google.com/cloud/answer/15549257",
                "https://developers.google.com/identity/protocols/oauth2"]},
    "cloud_access_key": {"response": "액세스 키 비활성화와 교체", "steps": [
        "IAM 사용자의 이 액세스 키를 Inactive 로 바꾼다(aws iam update-access-key --status Inactive).",
        "새 액세스 키를 만들어 사용처에 넣고 옛 키 마지막 사용 시각이 멈췄는지 확인한 뒤 옛 키를 삭제한다.",
        "CloudTrail 에서 이 액세스 키 ID로 들어온 호출(새 IAM 사용자와 새 키 그리고 인스턴스 생성)을 찾고 만든 자원을 지운다.",
        "이 키로 만든 임시 자격 증명이 있을 수 있으니 같은 사용자 정책에 aws:TokenIssueTime 거부 조건을 건다.",
    ], "docs": ["https://docs.aws.amazon.com/IAM/latest/UserGuide/id-credentials-access-keys-update.html",
                "https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_temp_control-access_disable-perms.html"]},
    "sts_session": {"response": "세션 무효화", "steps": [
        "임시 자격 증명은 지울 수 없다. 역할의 Revoke sessions 로 지금까지 발급된 세션을 모두 막는다(AWSRevokeOlderSessions 정책).",
        "세션을 받아 간 장기 자격 증명(액세스 키와 사용자)도 노출됐는지 확인하고 그렇다면 그 키를 비활성화한다.",
        "만료 시각(Expiration)이 이미 지났으면 무효화 대신 기록만 남긴다.",
    ], "docs": ["https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_revoke-sessions.html",
                "https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_temp.html"]},
    "project_key": {"response": "프로젝트 키 폐기와 교체", "steps": [
        "그 프로젝트의 키 목록에서 이 키를 삭제하고 새 키를 같은 프로젝트에 만든다.",
        "프로젝트 사용 한도와 허용 모델을 줄여 다음 노출의 피해 범위를 줄인다.",
    ], "docs": ["https://platform.openai.com/docs/api-reference/project-api-keys"]},
    "api_key": {"response": "폐기와 교체", "steps": [], "docs": []},
    "restricted_public_key": {"response": "범위 축소", "steps": [
        "HTTP 리퍼러나 앱 제한과 API 제한이 모두 걸려 있는지 확인하고 빠진 제한을 건다.",
        "제한 밖 호출이 보이면 키를 교체한다.",
    ], "docs": ["https://cloud.google.com/docs/authentication/api-keys-best-practices"]},
}


def key_kind(k: dict | None, found_kind: str | None = None) -> str:
    """키 종류. 키 목록의 kind 칸이 먼저고, 없으면 원문 구조로 정한 종류, 그것도 없으면 키 목록 칸으로 짐작한다."""
    k = k or {}
    for f in ("kind", "key_kind", "type"):
        v = k.get(f)
        if isinstance(v, str) and v:
            v = v.lower().replace("-", "_").replace(" ", "_")
            for name in KIND_WEIGHT:
                if v == name or v.startswith(name.split("_")[0]) and name != "api_key":
                    return name
            alias = {"admin": "admin_key", "organization_admin": "admin_key", "org_admin": "admin_key", "sa": "service_account",
                     "service_account_key": "service_account", "oauth": "oauth_client_secret", "oauth_client": "oauth_client_secret",
                     "iam_access_key": "cloud_access_key", "access_key": "cloud_access_key", "aws_access_key": "cloud_access_key",
                     "sts": "sts_session", "temporary": "sts_session", "session": "sts_session", "project": "project_key"}
            for a, name in alias.items():
                if v == a or v.startswith(a):
                    return name
    r = k.get("restrictions") or {}
    if isinstance(r, dict) and r.get("application") not in (None, "", "none") and r.get("apis") not in (None, "", "none"):
        return "restricted_public_key"
    if found_kind in KIND_WEIGHT:
        return found_kind
    kid = str(k.get("key_id") or "")
    if "admin" in kid:
        return "admin_key"
    if any(f in k for f in ("private_key_id", "client_email")):
        return "service_account"
    if "client_id" in k:
        return "oauth_client_secret"
    if any(f in k for f in ("access_key_id", "role_arn")):
        return "cloud_access_key"
    return "api_key"


def weight(kind: str) -> int:
    return KIND_WEIGHT.get(kind, 2)
