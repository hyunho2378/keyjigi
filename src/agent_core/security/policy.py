"""행동 정책 엔진(OWASP LLM06 Excessive Agency). LLM 이 낸 행동은 여기를 지나야만 실행된다.

검사 3곳(완전 중재, LLM06_ExcessiveAgency.md:76 "Complete mediation")
1. 계획 때(runtime.act): 승인 요청을 만들기 전
2. 수정 승인 때(runtime._resume, edit): 사람이 바꾼 인자도 같은 규칙
3. 실행 직전(PolicyAdapter.execute_action): 승인된 인자가 제공사 호출로 넘어가기 바로 앞

규칙
- 도구 이름은 rules.yaml actions 닫힌 목록 안. 인자 이름은 그 도구의 params 와 정확히 같아야 한다(빠짐, 덧붙임 모두 거부)
- 모든 값은 글자이고 길이 상한, 제어 문자 금지, 비밀값 금지, 인젝션 신호 금지
- 인자별 형식: provider 는 제공사 닫힌 목록(영문, 화면용 한국어 이름), key_id 와 repo 는 허용 목록, 월 한도는 0~1억 원 정수,
  branch 는 git 참조 형식(붙임표 시작, .., @{ 금지), body_path 는 결과물 폴더 안 상대 경로의 .md
- 실행 속도 상한: 도구별 1시간 N번(기본 10번). 넘으면 거부(폭주 차단)
"""
from __future__ import annotations

import re
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from ..masking import find_secrets
from .llm_guard import injection_signals

CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u202a-\u202e\u2066-\u2069]")
ID_RX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")  # $ 는 끝 줄바꿈 앞에서도 맞으므로 \Z
BRANCH_RX = re.compile(r"^(?!-)(?!.*\.\.)(?!.*@\{)(?!.*//)[A-Za-z0-9._/-]{1,100}(?<!\.lock)(?<!/)\Z")
PROVIDERS = {"openai", "anthropic", "google", "github", "오픈AI", "앤트로픽", "구글", "깃허브"}
FREE_TEXT_SIGNALS = {"override", "role", "exfil", "secret_request", "delimiter", "invisible_chars", "encoded"}
MAX_LEN = {"reason": 500, "title": 200, "body": 4000}
FREE_TEXT = {"reason", "title", "body", "message"}


@dataclass
class PolicyDecision:
    allowed: bool
    reasons: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"allowed": self.allowed, "reasons": self.reasons}


class PolicyDenied(PermissionError):
    def __init__(self, decision: PolicyDecision):
        super().__init__("정책 거부: " + ", ".join(decision.reasons))
        self.decision = decision


class ActionPolicy:
    def __init__(self, specs: list[dict], allowlist_fn, *, max_per_hour: int = 10, clock=time.time):
        self.specs = {s["name"]: s for s in specs}
        self.allowlist_fn = allowlist_fn  # 프로필이 바뀌면 허용 목록도 바뀌므로 함수로 받는다
        self.max_per_hour, self.clock = max_per_hour, clock
        self._runs: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, tool: str, args: dict) -> PolicyDecision:
        why: list[str] = []
        spec = self.specs.get(tool)
        if not spec:
            return PolicyDecision(False, [f"unknown_tool:{tool}"])
        if not isinstance(args, dict):
            return PolicyDecision(False, ["args_not_object"])
        params = set(spec["params"])
        extra, missing = set(args) - params, params - set(args)
        if extra:
            why.append(f"extra_args:{sorted(extra)}")
        if missing:
            why.append(f"missing_args:{sorted(missing)}")
        allow = set(self.allowlist_fn() or ())
        for k, v in args.items():
            if not isinstance(v, str):
                why.append(f"{k}:not_string")
                continue
            if len(v) > MAX_LEN.get(k, 300):
                why.append(f"{k}:too_long")
            if CTRL.search(v) or (k not in FREE_TEXT and re.search(r"[\r\n\t]", v)):
                why.append(f"{k}:control_chars")
            if find_secrets(v):
                why.append(f"{k}:contains_secret")
            sig = injection_signals(v)
            if k in FREE_TEXT:  # 서버가 쓴 사유 문장은 "즉시 폐기" 같은 행동 낱말을 담으므로 구조 공격 신호만 본다
                sig = [x for x in sig if x in FREE_TEXT_SIGNALS]
            if sig:
                why.append(f"{k}:injection:{'+'.join(sig)}")
            why += self._param_rule(k, v, spec, allow)
        return PolicyDecision(not why, why)

    @staticmethod
    def _param_rule(k: str, v: str, spec: dict, allow: set) -> list[str]:
        if k == "provider" and v not in PROVIDERS:
            return [f"provider:not_in:{sorted(PROVIDERS)}"]
        if k in ("key_id", "repo"):
            if not ID_RX.match(v):
                return [f"{k}:bad_format"]
            if k == spec.get("target_param") and v not in allow:
                return [f"{k}:not_allowlisted"]
        if k == "monthly_limit_krw":
            if not re.fullmatch(r"\d{1,9}", v) or int(v) > 100_000_000:
                return [f"{k}:not_int_0_to_1e8"]
        if k == "branch" and not BRANCH_RX.match(v):
            return [f"{k}:bad_ref"]
        if k == "body_path":
            p = PurePosixPath(v)
            if p.is_absolute() or ".." in p.parts or p.suffix != ".md" or "\\" in v or v.startswith("~"):
                return [f"{k}:outside_deliverables"]
        return []

    def enforce(self, tool: str, args: dict) -> PolicyDecision:
        """실행 직전 검사와 속도 상한. 통과하면 실행 기록에 1을 더한다."""
        d = self.check(tool, args)
        now = self.clock()
        with self._lock:
            q = self._runs[tool]
            while q and q[0] < now - 3600:
                q.popleft()
            if d.allowed and len(q) >= self.max_per_hour:
                d = PolicyDecision(False, [f"rate:{tool}:{self.max_per_hour}_per_hour"])
            if d.allowed:
                q.append(now)
        if not d.allowed:
            raise PolicyDenied(d)
        return d


class PolicyAdapter:
    """도메인 어댑터를 감싸 execute_action 앞에서 정책을 한 번 더 건다. 나머지 속성은 그대로 넘긴다."""

    def __init__(self, adapter, policy: ActionPolicy, on_deny=None):
        self._adapter, self._policy, self._on_deny = adapter, policy, on_deny

    def __getattr__(self, name):
        return getattr(self._adapter, name)

    def execute_action(self, name: str, args: dict, ctx):
        try:
            self._policy.enforce(name, args)
        except PolicyDenied as e:
            if self._on_deny:
                self._on_deny(name, args, e.decision)
            raise
        return self._adapter.execute_action(name, args, ctx)
