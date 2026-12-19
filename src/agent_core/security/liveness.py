"""키 생존 3상태 검증(살아 있음, 죽음, 확인 불가)과 폐기 뒤 2단계 재검증.

규칙
- 대상은 보관소(vault)에 사용자가 자기 키로 등록한 이름표뿐이다. 값을 직접 받는 함수는 없다.
  커넥터가 찾은 남의 키(지문만 있는 값)는 이 모듈에 들어올 길이 없다.
- 제공사별 읽기 전용, 비용 0 엔드포인트만 GET 한다(모델 목록). 모델 호출, 쓰기, 결제 API 는 부르지 않는다.
- 응답 본문은 저장하지 않는다. 오류 종류(error.type, error.status) 1개만 이유로 남긴다.
- 폐기는 2단계다. 제공사가 폐기 요청을 받아들였다(accepted)는 사실과 키가 실제로 죽었다(confirmed)는 사실을 따로 적고,
  재검증에서 dead 가 나와야만 폐기 완료로 닫는다(kingfisher docs/REVOCATION_PROVIDERS.md:88-89,
  docs/MULTI_STEP_REVOCATION.md:76-77 의 "accepted, not confirmed" 구분을 따른다).

3상태 판정 기준(trufflehog 의 verified, unverified, unknown 개념을 참고해 새로 썼다. AGPL 코드는 복사하지 않았다)
- alive: 200
- dead: 401, 또는 오류 종류가 인증 실패(authentication_error, invalid_api_key, API_KEY_INVALID)
- unknown: 그 밖의 모든 경우(403 권한, 429 속도 제한, 5xx, 연결 오류, 400 요청 오류). 확인 불가를 죽음으로 세지 않는다
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass

from ..live.http import HttpClient
from .egress import EgressBlocked
from .state import SecurityDB
from .vault import Vault, VaultError

ALIVE, DEAD, UNKNOWN = "alive", "dead", "unknown"

PROBES: dict[str, dict] = {
    "openai": {"url": "https://api.openai.com/v1/models", "header": lambda k: {"Authorization": f"Bearer {k}"},
               "dead_types": {"invalid_api_key", "invalid_request_error:invalid_api_key", "account_deactivated"}},
    "anthropic": {"url": "https://api.anthropic.com/v1/models?limit=1",
                  "header": lambda k: {"x-api-key": k, "anthropic-version": "2023-06-01"},
                  "dead_types": {"authentication_error"}},
    "google": {"url": "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1",
               "header": lambda k: {"x-goog-api-key": k},
               "dead_types": {"API_KEY_INVALID", "API_KEY_EXPIRED"}},
}
PROBE_HOSTS = {"api.openai.com", "api.anthropic.com", "generativelanguage.googleapis.com"}


@dataclass
class LivenessResult:
    label: str
    provider: str
    state: str
    http_status: int | None
    reason: str
    checked_at: str
    endpoint: str


def _error_type(body: bytes) -> str:
    try:
        d = json.loads(body[:20000] or b"{}")
    except (ValueError, UnicodeDecodeError):
        return ""
    err = d.get("error") if isinstance(d, dict) else None
    if isinstance(err, dict):
        parts = [str(err.get(k)) for k in ("type", "code", "status") if err.get(k)]
        for det in err.get("details") or []:
            if isinstance(det, dict) and det.get("reason"):
                parts.append(str(det["reason"]))
        return ":".join(parts)[:120]
    if isinstance(d, dict) and d.get("type") == "error":
        return str((d.get("error") or {}).get("type", ""))[:120]
    return ""


def classify(provider: str, status: int | None, body: bytes = b"") -> tuple[str, str]:
    if status is None:
        return UNKNOWN, "no_response"
    if status == 200:
        return ALIVE, "ok"
    et = _error_type(body)
    dead_types = PROBES[provider]["dead_types"]
    if status == 401 or any(t in et.split(":") for t in dead_types) or et in dead_types:
        return DEAD, et or f"http_{status}"
    return UNKNOWN, et or f"http_{status}"


class LivenessChecker:
    def __init__(self, vault: Vault, db: SecurityDB, transport=None, sleep=time.sleep):
        self.vault, self.db, self.sleep = vault, db, sleep
        self.http = HttpClient("key-liveness", rate_per_min=20, max_retries=2, allowed_hosts=set(PROBE_HOSTS),
                               transport=transport, sleep=sleep, timeout_s=15)

    def check(self, label: str, purpose: str = "manual") -> LivenessResult:
        rec = self.vault.record(label)  # 등록되지 않은 이름표는 여기서 VaultError
        if not rec.owner_confirmed or rec.origin != "user_registered":
            raise VaultError("자기 키로 등록한 이름표만 검증한다")
        probe = PROBES[rec.provider]
        status, body = None, b""
        try:
            with self.vault.get(label) as sv:
                headers = probe["header"](sv.reveal())
                try:
                    r = self.http.get(probe["url"], headers=headers)
                finally:
                    headers.clear()
            status, body = r.status, r.body
            state, reason = classify(rec.provider, status, body)
        except (EgressBlocked, OSError) as e:
            state, reason = UNKNOWN, type(e).__name__
        body = b""
        res = LivenessResult(label, rec.provider, state, status, reason, time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                             probe["url"].split("?")[0])
        self.db.add_check(label, rec.provider, state, status, reason, purpose)
        return res

    # ----- 폐기 2단계 -----
    def record_revocation(self, label: str, *, accepted: bool, provider_status: int | None = None, note: str = "") -> dict:
        rec = self.vault.record(label)
        d = {"label": label, "provider": rec.provider, "stage": "revoke_requested" if accepted else "revoke_rejected",
             "requested_at": time.time(), "provider_status": provider_status, "accepted": accepted,
             "confirmed_at": None, "checks": [], "note": note}
        self.db.put_revocation(d)
        return self.db.revocation(label)

    def confirm_revocation(self, label: str, attempts: int = 3, interval_s: float = 20.0) -> dict:
        """폐기 요청이 받아들여진 키를 다시 검증한다. dead 가 나와야 revoked_confirmed 로 닫는다."""
        d = self.db.revocation(label)
        if not d or not d["accepted"]:
            raise VaultError("받아들여진 폐기 요청이 없다")
        for i in range(max(1, attempts)):
            res = self.check(label, purpose="revocation_confirm")
            d["checks"].append({"state": res.state, "http_status": res.http_status, "reason": res.reason, "at": res.checked_at})
            if res.state == DEAD:
                d["stage"], d["confirmed_at"] = "revoked_confirmed", time.time()
                break
            d["stage"] = "revoke_pending_still_alive" if res.state == ALIVE else "revoke_unconfirmed"
            if i + 1 < attempts:
                self.sleep(interval_s * (2 ** i))  # 제공사 전파 지연을 기다린다
        self.db.put_revocation(d)
        return self.db.revocation(label)


def result_dict(r: LivenessResult) -> dict:
    return asdict(r)
