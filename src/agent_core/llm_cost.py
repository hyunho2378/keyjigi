"""유료 모델(Claude API) 호출 경로와 비용 장부, 하드 가드.

- 키는 파일(기본 ~/.config/keyjigi/anthropic.env, 없으면 같은 폴더의 anthropic*.env 첫 파일, `ANTHROPIC_API_KEY=...`)에서 이 프로세스의 환경변수로만 읽는다.
  저장소, 로그, 추적, 출력 어디에도 쓰지 않는다. 오류 글도 mask_text 를 거친다.
- 호출마다 토큰 수(입력, 출력, 캐시 읽기와 쓰기)와 비용을 더하고 run_meta.json 에 남긴다.
- 하드 가드: 호출 전에 이번 실행 누적 + 이번 호출 최대 추정이 실행 상한(기본 5달러)을 넘거나,
  작업 전체 누적(장부 파일) + 같은 추정이 전체 상한(기본 20달러)을 넘으면 BudgetExceeded 로 멈춘다.
- 예산 단계 이름은 키지기 비용 규칙과 같은 LiteLLM 이름이다: soft_budget_crossed, threshold_crossed, budget_crossed.
  키지기가 사용자 키를 지키는 규칙으로 자기 실행 비용도 지킨다.
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler

from .domain_loader import ROOT
from .masking import mask_text

# 달러 / 100만 토큰(입력, 출력). 캐시 읽기는 입력의 0.1배, 캐시 쓰기는 1.25배(Anthropic 가격 규칙)
PRICES = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0)}
DEFAULT_MODEL = "anthropic:claude-opus-5-5"
def _default_key_file() -> Path:
    d = Path.home() / ".config" / "keyjigi"
    p = d / "anthropic.env"
    if p.is_file() or not d.is_dir():
        return p
    return next(iter(sorted(d.glob("anthropic*.env"))), p)


KEY_FILE = Path(os.getenv("KEYJIGI_ANTHROPIC_ENV") or _default_key_file())


class BudgetExceeded(RuntimeError):
    """비용 상한에 닿을 호출. 재생을 멈춘다(보류로 바꾸지 않는다)."""


def load_anthropic_key(path: Path | None = None) -> bool:
    """키 파일의 ANTHROPIC_API_KEY 를 이 프로세스 환경변수로만 읽는다. 값은 돌려주지 않는다."""
    if os.getenv("ANTHROPIC_API_KEY"):
        return True
    p = Path(path or KEY_FILE)
    if not p.exists():
        return False
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("export "):
            line = line[7:]
        if line.startswith("ANTHROPIC_API_KEY="):
            v = line.split("=", 1)[1].strip().strip('"').strip("'")
            if v:
                os.environ["ANTHROPIC_API_KEY"] = v
                return True
    return False


def caps() -> tuple[float, float]:
    return float(os.getenv("KEYJIGI_RUN_CAP_USD", "5")), float(os.getenv("KEYJIGI_TOTAL_CAP_USD", "20"))


def ledger_path() -> Path:
    return Path(os.getenv("KEYJIGI_COST_LEDGER") or ROOT / "var" / "cost" / "anthropic_spend.jsonl")


def total_spent(path: Path | None = None) -> float:
    p = Path(path or ledger_path())
    if not p.exists():
        return 0.0
    return round(sum(json.loads(l).get("cost_usd", 0.0) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()), 6)


def budget_alerts(spent: float, cap: float) -> list[str]:
    out = []
    if spent >= cap * 0.6:
        out.append("soft_budget_crossed")
    if cap - spent <= cap * 0.15:
        out.append("threshold_crossed")
    if spent >= cap:
        out.append("budget_crossed")
    return out


class CostMeter(BaseCallbackHandler):
    """모델 호출마다 토큰과 비용을 더하고, 호출 전에 상한을 확인한다. 모델 객체의 callbacks 에 붙인다."""
    raise_error = True  # on_chat_model_start 의 BudgetExceeded 가 호출을 실제로 막는다

    def __init__(self, model: str, *, run_id: str = "", max_tokens: int = 2048):
        self.model, self.run_id, self.max_tokens = model, run_id, max_tokens
        self.pin, self.pout = PRICES.get(model, (15.0, 75.0))  # 모르는 모델은 비싸게 잡는다
        self.run_cap, self.total_cap = caps()
        self.calls = self.input_tokens = self.output_tokens = self.cache_read = self.cache_write = 0
        self.cost = 0.0
        self.blocked = 0
        self.by_stage: dict[str, dict] = {}
        self.started_total = total_spent()
        self.lock = threading.Lock()
        self.stage = "judge"

    def _est(self, messages) -> float:
        chars = sum(len(str(getattr(m, "content", m))) for batch in messages for m in batch)
        return (chars / 1.5) * self.pin / 1e6 + self.max_tokens * self.pout / 1e6  # 한국어는 글자 1.5개에 1토큰으로 넉넉히

    def on_chat_model_start(self, serialized, messages, **kwargs) -> Any:
        est = self._est(messages)
        with self.lock:
            run_after = self.cost + est
            total_after = self.started_total + self.cost + est
            if run_after > self.run_cap or total_after > self.total_cap:
                self.blocked += 1
                raise BudgetExceeded(f"비용 상한: 이번 실행 {self.cost:.4f}달러 + 추정 {est:.4f}달러(상한 {self.run_cap}),"
                                     f" 전체 {self.started_total + self.cost:.4f}달러(상한 {self.total_cap})")

    def on_llm_end(self, response, **kwargs) -> Any:
        u = {}
        for gens in response.generations:
            for g in gens:
                um = getattr(getattr(g, "message", None), "usage_metadata", None) or {}
                for k in ("input_tokens", "output_tokens"):
                    u[k] = u.get(k, 0) + int(um.get(k) or 0)
                det = um.get("input_token_details") or {}
                u["cache_read"] = u.get("cache_read", 0) + int(det.get("cache_read") or 0)
                u["cache_write"] = u.get("cache_write", 0) + int(det.get("cache_creation") or 0)
        if not u:
            return
        # langchain 의 input_tokens 는 캐시 읽기와 쓰기를 포함한다
        plain = max(0, u["input_tokens"] - u["cache_read"] - u["cache_write"])
        c = (plain * self.pin + u["cache_read"] * self.pin * 0.1 + u["cache_write"] * self.pin * 1.25
             + u["output_tokens"] * self.pout) / 1e6
        with self.lock:
            self.calls += 1
            self.input_tokens += u["input_tokens"]
            self.output_tokens += u["output_tokens"]
            self.cache_read += u["cache_read"]
            self.cache_write += u["cache_write"]
            self.cost += c
            st = self.by_stage.setdefault(self.stage, {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0})
            st["calls"] += 1
            st["input_tokens"] += u["input_tokens"]
            st["output_tokens"] += u["output_tokens"]
            st["cost_usd"] = round(st["cost_usd"] + c, 6)
            self._persist(c, u)

    def _persist(self, c: float, u: dict) -> None:
        p = ledger_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"at": datetime.now().astimezone().isoformat(timespec="seconds"), "run_id": self.run_id,
                                "model": self.model, "stage": self.stage, **u, "cost_usd": round(c, 6)}) + "\n")

    def summary(self) -> dict:
        total = self.started_total + self.cost
        return {"provider": "anthropic", "model": self.model, "calls": self.calls,
                "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                "cache_read_tokens": self.cache_read, "cache_write_tokens": self.cache_write,
                "cost_usd": round(self.cost, 4), "price_usd_per_mtok": {"input": self.pin, "output": self.pout},
                "by_stage": self.by_stage, "blocked_calls": self.blocked,
                "budget": {"run_cap_usd": self.run_cap, "total_cap_usd": self.total_cap,
                           "total_spent_before_usd": round(self.started_total, 4), "total_spent_after_usd": round(total, 4),
                           "run_alerts": budget_alerts(self.cost, self.run_cap),
                           "total_alerts": budget_alerts(total, self.total_cap)}}


def make_claude(spec: str, run_id: str = ""):
    """`anthropic:<모델>` 으로 ChatAnthropic 을 만든다. 키는 파일에서 환경변수로만 읽는다."""
    from langchain_anthropic import ChatAnthropic
    name = spec.split(":", 1)[1] if ":" in spec else spec
    if not load_anthropic_key():
        raise RuntimeError("ANTHROPIC_API_KEY 가 없다. KEYJIGI_ANTHROPIC_ENV 파일을 확인한다.")
    max_tokens = int(os.getenv("KEYJIGI_MAX_TOKENS", "2048"))
    meter = CostMeter(name, run_id=run_id, max_tokens=max_tokens)
    model = ChatAnthropic(model=name, max_tokens=max_tokens, timeout=120, max_retries=2,
                          callbacks=[meter])
    METERS[id(model)] = meter
    return model, f"anthropic:{name}", meter


METERS: dict[int, CostMeter] = {}


def meter_of(model) -> CostMeter | None:
    return METERS.get(id(model)) if model is not None else None


def safe_error(e: Exception) -> str:
    return mask_text(f"{type(e).__name__}: {str(e)[:300]}")
