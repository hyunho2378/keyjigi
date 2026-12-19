"""안티그래비티 CLI 모델 공급자(antigravity:<model_id>). 예: KEYJIGI_MODEL=antigravity:gemini-4-neon-xhigh

이 맥에 구글 계정(OAuth)으로 로그인한 안티그래비티 CLI를 subprocess 로 부른다. API 키 과금 경로
(GEMINI_API_KEY)는 쓰지 않는다. 실행 파일은 `agy`(print 모드)를 먼저 쓰고, 언어 서버가 떠 있는
세션에서는 `agentapi new-conversation` 후 `get-conversation-metadata` 폴링으로 답을 받는다.

판정은 규칙 엔진이 정한다. 이 모델은 Verdict(근거 인용과 초안)와 근거 요약, 사건 메모 글만 쓴다.
CLI 는 빈 작업 폴더에서 돌려 저장소 파일을 읽거나 고치지 못하게 한다.
"""
from __future__ import annotations

import json
import os
import re
import shutil
# 안티그래비티 실행 파일 2개만 절대 경로와 고정 인자 목록으로 부른다(_exe 가 확인)
import subprocess  # nosec B404
import tempfile
import time
from pathlib import Path
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda

from .masking import mask_text
from .security.envaudit import child_env

HOME = Path.home()
AGY = os.getenv("ANTIGRAVITY_AGY", str(HOME / ".gemini" / "bin" / "agy"))
AGENTAPI = os.getenv("ANTIGRAVITY_AGENTAPI", str(HOME / ".gemini" / "antigravity-cli" / "bin" / "agentapi"))


def _exe(path: str) -> str:
    """실행 파일은 절대 경로의 실제 파일만 받는다(PATH 검색과 상대 경로를 쓰지 않는다)."""
    p = Path(path).expanduser()
    if not p.is_absolute():
        raise AntigravityError(f"실행 파일은 절대 경로여야 한다: {p.name}")
    if not (p.is_file() and os.access(p, os.X_OK)):
        raise AntigravityError(f"실행 파일 없음: {p}")
    return str(p.resolve())


class AntigravityError(RuntimeError):
    pass


def _flatten(messages: list[BaseMessage]) -> str:
    """대화를 글 1개로 만든다. 도구 결과는 <tool_result> 로 감싼다. 비밀값은 다시 한 번 가린다."""
    parts = []
    for m in messages:
        c = m.content if isinstance(m.content, str) else json.dumps(m.content, ensure_ascii=False)
        if isinstance(m, SystemMessage):
            parts.append(f"<system>\n{c}\n</system>")
        elif isinstance(m, HumanMessage):
            parts.append(f"<user>\n{c}\n</user>")
        elif isinstance(m, ToolMessage):
            parts.append(f"<tool_result name=\"{m.name}\">\n{c}\n</tool_result>")
        elif isinstance(m, AIMessage):
            calls = "".join(f"\n<tool_call name=\"{tc['name']}\">{json.dumps(tc['args'], ensure_ascii=False)}</tool_call>"
                            for tc in (m.tool_calls or []))
            parts.append(f"<assistant>\n{c}{calls}\n</assistant>")
    parts.append("위 대화의 마지막 요청에 답한다. 파일을 읽거나 쓰는 도구, 명령 실행 도구는 쓰지 않는다. 답만 출력한다.")
    return mask_text("\n\n".join(parts))


def _extract_json(text: str) -> Any:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if m:
        text = m.group(1)
    else:
        s, e = text.find("{"), text.rfind("}")
        if s >= 0 and e > s:
            text = text[s:e + 1]
    return json.loads(text)


class ChatAntigravity(BaseChatModel):
    model_id: str = "gemini-4-neon-xhigh"
    timeout_s: int = 300
    retries: int = 2
    last_usage: dict = {}
    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "antigravity"

    def bind_tools(self, tools, **kwargs):
        return self  # 도구 호출은 프로토콜 미들웨어가 정한다. 이 모델은 글과 JSON 만 쓴다

    # ----- CLI 호출 -----
    def _run(self, argv: list[str]) -> subprocess.CompletedProcess:
        work = tempfile.mkdtemp(prefix="keyjigi-agy-")  # 빈 작업 폴더
        try:
            # 자식 프로세스에는 최소 환경만 넘긴다(API 키 과금 경로와 다른 비밀값 변수를 빼고 OAuth 로그인 경로는 HOME 으로 찾는다)
            env = child_env()
            exe = _exe(argv[0])
            return subprocess.run([exe, *argv[1:]], cwd=work, env=env, capture_output=True, text=True,  # nosec B603  # nosemgrep: python.lang.security.audit.dangerous-subprocess-use-audit.dangerous-subprocess-use-audit
                                  timeout=self.timeout_s + 30, check=False)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def call(self, prompt: str, json_schema: dict | None = None) -> str:
        err = None
        for attempt in range(self.retries + 1):
            try:
                return self._call_agy(prompt, json_schema) if Path(AGY).expanduser().is_file() else self._call_agentapi(prompt)
            except (AntigravityError, subprocess.TimeoutExpired, json.JSONDecodeError) as e:
                err = e
                time.sleep(2 * (attempt + 1))
        raise AntigravityError(f"안티그래비티 호출 실패: {err}")

    def _call_agy(self, prompt: str, json_schema: dict | None) -> str:
        argv = [AGY, "-p", prompt, "--model", self.model_id, "--output-format", "json",
                "--print-timeout", f"{self.timeout_s}s", "--disable-slash-commands"]
        if json_schema:
            argv += ["--json-schema", json.dumps(json_schema, ensure_ascii=False)]
        cp = self._run(argv)
        out = (cp.stdout or "").strip()
        if not out:
            raise AntigravityError(f"빈 응답(code {cp.returncode}): {(cp.stderr or '')[:200]}")
        data = json.loads(out.splitlines()[-1] if not out.startswith("{") else out)
        if data.get("status") != "SUCCESS":
            raise AntigravityError(f"status={data.get('status')} {str(data)[:200]}")
        self.last_usage = data.get("usage") or {}
        self.calls += 1
        return str(data.get("response") or "")

    def _call_agentapi(self, prompt: str) -> str:
        """언어 서버가 떠 있는 세션용: 대화를 만들고 메타데이터를 폴링한다."""
        cp = self._run([AGENTAPI, "new-conversation", f"--model={self.model_id}", "--title=keyjigi", prompt])
        data = json.loads(cp.stdout or "{}")
        if "error" in data:
            raise AntigravityError(data["error"])
        cid = data.get("conversation_id") or data.get("id")
        deadline = time.time() + self.timeout_s
        while time.time() < deadline:
            meta = json.loads(self._run([AGENTAPI, "get-conversation-metadata", cid]).stdout or "{}")
            if str(meta.get("status", "")).upper() in ("SUCCESS", "DONE", "IDLE", "COMPLETED") and meta.get("response"):
                return str(meta["response"])
            time.sleep(2)
        raise AntigravityError("응답 대기 시간 초과")

    # ----- LangChain 규약 -----
    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        text = self.call(_flatten(list(messages)))
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])

    def with_structured_output(self, schema, *, method: str | None = None, include_raw: bool = False, **kwargs):
        js = schema.model_json_schema() if hasattr(schema, "model_json_schema") else schema

        def run(inp):
            msgs = inp if isinstance(inp, list) else [HumanMessage(content=str(inp))]
            prompt = _flatten(msgs) + "\n\nJSON 스키마에 맞는 JSON 객체 1개만 출력한다:\n" + json.dumps(js, ensure_ascii=False)
            raw = self.call(prompt, js)
            data = _extract_json(raw)
            return schema.model_validate(data) if hasattr(schema, "model_validate") else data
        return RunnableLambda(run)
