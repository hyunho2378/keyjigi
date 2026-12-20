"""가짜 제공사 API(OpenAI, Anthropic, Google, GitHub 흉내). 실제 계정은 건드리지 않는다.

상태는 out/<run>/providers.json 1개 파일에 둔다. 모든 쓰기 호출은 멱등 키를 받고, 같은 키가 다시 오면
처음 결과를 그대로 돌려준다. 키 생존 상태는 3가지다(kingfisher 방식): valid(유효), revoke_requested(폐기 요청 수락),
revoked(폐기 완료). 구글 키는 폐기 요청 뒤 확인 호출을 해야 revoked로 바뀐다.
"""
from __future__ import annotations

import json
from pathlib import Path

ENDPOINTS = {
    ("openai", "revoke"): "DELETE /v1/organization/projects/{project}/api_keys/{key_id}",
    ("anthropic", "revoke"): "POST /v1/organizations/api_keys/{key_id} {{\"status\": \"inactive\"}}",
    ("google", "revoke"): "POST /v2/projects/{project}/locations/global/keys/{key_id}:delete",
    ("openai", "limit"): "POST /v1/organization/projects/{project} {{\"budget\": {{\"hard_limit\": ...}}}}",
    ("anthropic", "limit"): "POST /v1/organizations/workspaces/{project}/spend_limit",
    ("google", "limit"): "PATCH /v1/billingAccounts/-/budgets/{project} (Gemini 프로젝트 지출 상한)",
    ("openai", "check"): "GET /v1/me",
    ("anthropic", "check"): "GET /v1/models",
    ("google", "check"): "GET /v1beta/models?key=…",
    ("github", "pr"): "POST /repos/minjun-dev/{repo}/pulls",
}


class FakeProviders:
    def __init__(self, path: Path):
        self.path = path
        self.state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {
            "keys": {}, "limits": {}, "prs": [], "idempotency": {}, "calls": []}

    def save(self) -> None:
        self.path.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")

    def sync_inventory(self, keys: list[dict]) -> None:
        """키 목록 상태를 처음 한 번 제공사 상태로 옮긴다(이미 있는 키는 그대로)."""
        for k in keys:
            if not isinstance(k, dict) or not isinstance(k.get("key_id"), str):
                continue  # 키 이름이 없는 항목은 제공사 상태로 옮기지 않는다
            self.state["keys"].setdefault(k["key_id"], {
                "provider": str(k.get("provider") or ""), "project": str(k.get("project") or ""),
                "status": "revoked" if k.get("status") == "revoked" else "valid", "revoke_requested_at": None})
        self.save()

    def _call(self, provider: str, op: str, at: str, **fmt) -> str:
        ep = ENDPOINTS.get((provider, op), f"{provider} 콘솔 {op}").format(**fmt)
        self.state["calls"].append({"at": at, "provider": provider, "op": op, "endpoint": ep})
        return ep

    def _idem(self, idem: str):
        return self.state["idempotency"].get(idem)

    def check(self, key_id: str, at: str) -> str:
        """읽기 호출로 생존 상태를 확인한다. 폐기 요청 뒤 확인 호출이 오면 revoked로 확정한다."""
        k = self.state["keys"].get(key_id)
        if not k:
            return "unknown"
        self._call(k.get("provider", ""), "check", at)
        if k.get("status") == "revoke_requested":
            k["status"] = "revoked"   # 확인 호출이 401로 거절됨
            k["revoked_confirmed_at"] = at
        self.save()
        return k.get("status", "unknown")

    def status(self, key_id: str) -> str:
        return (self.state["keys"].get(key_id) or {}).get("status", "unknown")

    def revoke(self, key_id: str, idem: str, at: str, reason: str) -> dict:
        if (prev := self._idem(idem)):
            return {**prev, "duplicate": True}
        k = self.state["keys"].setdefault(key_id, {"provider": "", "project": "", "status": "valid", "revoke_requested_at": None})
        ep = self._call(k.get("provider", ""), "revoke", at, project=k.get("project", ""), key_id=key_id)
        k["status"] = "revoke_requested"
        k["revoke_requested_at"] = at
        k["revoke_reason"] = reason
        res = {"endpoint": ep, "accepted": True, "status": "revoke_requested"}
        if k.get("provider") in ("openai", "anthropic"):
            res["status"] = self.check(key_id, at)  # 바로 확인 호출
        self.state["idempotency"][idem] = res
        self.save()
        return res

    def set_limit(self, key_id: str, monthly_krw: int, idem: str, at: str) -> dict:
        if (prev := self._idem(idem)):
            return {**prev, "duplicate": True}
        k = self.state["keys"].get(key_id) or {}
        ep = self._call(k.get("provider", ""), "limit", at, project=k.get("project", ""))
        self.state["limits"][key_id] = {"monthly_limit_krw": monthly_krw, "hard_enforcement": True, "at": at}
        res = {"endpoint": ep, "accepted": True, "monthly_limit_krw": monthly_krw}
        self.state["idempotency"][idem] = res
        self.save()
        return res

    def create_pr(self, repo: str, title: str, branch: str, body_path: str, idem: str, at: str) -> dict:
        if (prev := self._idem(idem)):
            return {**prev, "duplicate": True}
        ep = self._call("github", "pr", at, repo=repo)
        number = 100 + len(self.state["prs"]) + 1
        pr = {"repo": repo, "number": number, "title": title, "branch": branch, "body_path": body_path,
              "state": "open", "draft": True, "at": at, "url": f"https://github.com/minjun-dev/{repo}/pull/{number}"}
        self.state["prs"].append(pr)
        res = {"endpoint": ep, "accepted": True, "pr": pr}
        self.state["idempotency"][idem] = res
        self.save()
        return res
