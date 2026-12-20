"""결합 방식 판단 권한(비대칭): 외부 행동은 규칙의 개입에서만, 묻는 일은 적극적으로, 개입→보류는 일정, 이력, 원칙 근거가 있을 때."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "domain" / "apikey_guard"))
import adapter as A  # noqa: E402

PROFILE = SimpleNamespace(data={"targets": ["gemini-prod"], "budget": {"max_budget_krw": 50000}})


def rule(decision, code, action=None, tier="gray"):
    return {"decision": decision, "reason_code": code, "action_kind": action, "tier": tier, "rule_ids": ["R"],
            "evidence": ["hour_cost_krw: 4200"], "metrics": {"key_id": "gemini-prod"}, "explain": "규칙 설명.",
            "outputs": []}


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("KEYJIGI_JUDGE", "combined")
    A.RUN.update(profile=PROFILE, ev=SimpleNamespace(source="usage_snapshot", payload={"key_id": "gemini-prod"}))


def run(r, decision, code, action="none", quote_tools=None, draft="", **raw_extra):
    qt = quote_tools or {}
    raw = {"decision": decision, "reason_code": code, "action": action, "evidence_quotes": list(qt),
           "rationale": "LLM 이유", "draft": draft, "confidence": 0.95, **raw_extra}
    rec = {"model": "anthropic:claude-opus-5-5", "llm": {"raw_verdict": raw, "tool_quotes": list(qt), "quote_tools": qt},
           "validation": {"stripped_quotes": [], "changes": []}}
    v = {"decision": decision, "reason_code": code, "evidence_quotes": list(qt), "draft": draft}
    final, _ = A.finalize(v, rec, {"rule": r}, PROFILE)
    return final, rec["arbitration"]


def test_hold_to_act_becomes_high_priority_question():
    final, arb = run(rule("hold", "cost_rising"), "act", "suspected_abuse", "revoke_key",
                     {"1시간 비용: 62,000원": ["get_usage_history"], "요청 수: 40건": ["read_source"]})
    assert final["decision"] == "hold" and final["reason_code"] == "cost_rising"
    assert final["priority"] == "high" and final["confirm_question"].endswith("정해 주실 수 있나요?") and "키를 지금 폐기할지" in final["confirm_question"]
    assert arb["authority"]["result"] == "ask_high_priority"


def test_llm_written_question_is_kept():
    final, _ = run(rule("hold", "cost_rising"), "act", "suspected_abuse", "revoke_key", draft="지금 키를 폐기할까?")
    assert final["confirm_question"] == "지금 키를 폐기할까?"


def test_silent_to_act_becomes_question_and_silent_to_hold_allowed():
    final, _ = run(rule("silent", "scheduled_job"), "act", "suspected_abuse", "revoke_key")
    assert final["decision"] == "hold" and final["reason_code"] == "needs_more_context"
    final, _ = run(rule("silent", "scheduled_job"), "hold", "cost_rising")
    assert final["decision"] == "hold" and final["reason_code"] == "cost_rising"


def test_hold_not_lowered_to_silent():
    final, arb = run(rule("hold", "cost_rising"), "silent", "scheduled_job")
    assert final["decision"] == "hold" and arb["authority"]["result"] == "rule"


def test_rule_act_keeps_rule_action_and_takes_llm_args():
    final, arb = run(rule("act", "suspected_abuse", "set_spend_limit"), "act", "suspected_abuse", "revoke_key",
                     {"1시간 비용: 62,000원": ["get_usage_history"]}, limit_krw="20,000", steps=["한도 낮추기", "키 교체"])
    assert final["decision"] == "act" and final["action"] == "set_spend_limit"
    assert final["llm_args"]["monthly_limit_krw"] == "20000" and final["llm_args"]["steps"] == ["한도 낮추기", "키 교체"]
    assert "순서: 1) 한도 낮추기" in final["draft"]


def test_rule_act_without_action_kind_lets_llm_choose():
    final, _ = run(rule("act", "suspected_abuse", None), "act", "suspected_abuse", "set_spend_limit", limit_krw="900000")
    assert final["action"] == "set_spend_limit" and "monthly_limit_krw" not in final["llm_args"]  # 프로필 한도 넘는 값은 버린다


def test_act_lowered_to_hold_only_with_schedule_history_or_principle_basis():
    r = rule("act", "job_overrun", "set_spend_limit")
    final, arb = run(r, "hold", "cost_rising", quote_tools={"1시간 비용: 1,200원": ["get_usage_history"]})
    assert final["decision"] == "act" and arb["authority"]["result"] == "rule"
    final, arb = run(r, "hold", "cost_rising", quote_tools={"작업: 평가 14:00~15:30": ["get_schedule"]})
    assert final["decision"] == "hold" and arb["authority"]["result"] == "lowered_to_hold"
    final, _ = run(r, "silent", "scheduled_job", quote_tools={"예산 원칙": ["get_profile"]})
    assert final["decision"] == "hold" and final["reason_code"] == "needs_more_context"


def test_floor_rule_is_final():
    final, arb = run(rule("silent", "test_key", tier="floor"), "hold", "cost_rising")
    assert final["decision"] == "silent" and arb["authority"]["result"] == "rule"


def test_llm_only_mode_untouched(monkeypatch):
    monkeypatch.setenv("KEYJIGI_JUDGE", "llm")
    final, arb = run(rule("hold", "cost_rising"), "act", "suspected_abuse", "revoke_key")
    assert final["decision"] == "act" and "authority" not in arb


def test_low_confidence_llm_keeps_rule_default():
    """5차 확신도 중재: 규칙과 다른 결정은 LLM 확신도(자기 일관성 비율을 곱함)가 규칙 확신도보다 높을 때만 간다."""
    r = {**rule("silent", "within_usual"), "judgment": {"confidence_raw": 0.8}}
    final, arb = run(r, "hold", "cost_rising", confidence=0.6)
    assert final["decision"] == "silent" and arb["authority"]["result"] == "rule"
    final, arb = run(r, "hold", "cost_rising", confidence=0.9)
    assert final["decision"] == "hold"
