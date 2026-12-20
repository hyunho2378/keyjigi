"""7차: 봉인 1 학습용 오답에서 정한 일반 원리(감싼 비밀값, 키 본문 없는 원문, 플랫폼 침해 공지, 제공사가 끈 키,
위험도표 상한, 봉인 1 분할, 예상 손실 계산식)."""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOM = ROOT / "domain" / "apikey_guard"
sys.path.insert(0, str(DOM))


@pytest.fixture(scope="module")
def ad():
    from agent_core.domain_loader import load_domain
    return load_domain("apikey_guard")


def test_unwrap_secret_keeps_key_body(ad):
    body, wrap = ad.unwrap_secret("base64(base64(AIzaSyE4rT6yU8iO0pA2sD4fG6hJ8kL0zXJnRS))")
    assert body.endswith("JnRS") and wrap == "base64(base64"
    p = ad.redact({"secret": "base64(base64(AIzaSyE4rT6yU8iO0pA2sD4fG6hJ8kL0zXJnRS))"})
    assert p["secret_last4"] == "JnRS" and not p.get("secret_redacted")
    assert ad._match_ref("RS))", {}) is None


@pytest.mark.parametrize("secret", ["sk-ant-api03-[REDACTED]-FRAA", "${GEMINI_API_KEY}", "", "********abcd"])
def test_no_key_body_is_redacted(ad, secret):
    assert ad.redact({"secret": secret}).get("secret_redacted") is True


def test_breach_notice_scope():
    import akg_risk as K
    inv = {"gemini-grad": {"provider": "google", "created_at": "2026-08-11"},
           "anth-grad-prod": {"provider": "anthropic", "created_at": "2026-09-20"},
           "openai-grad": {"provider": "openai", "created_at": "2027-01-15"},
           "gemini-lab": {"provider": "google", "created_at": "2026-06-01", "locations": ["smithery"]}}
    # 비밀값 이름으로 좁힌다
    t = "CI 실행이 비밀값을 훔쳐 올리는 악성 버전을 설치했습니다. 주입된 비밀값은 GEMINI_API_KEY와 ANTHROPIC_API_KEY입니다."
    assert K.breach_notice(t)
    assert K.scope_keys(t, ["gemini-grad", "anth-grad-prod", "openai-grad"], inv) == ["gemini-grad", "anth-grad-prod"]
    # 기준일 이전에 만든 키만
    t2 = "2027. 1. 10. 이전에 저장한 환경변수가 조회된 기록을 확인했습니다. 그 전에 넣은 비밀값은 모두 교체해 주세요."
    assert K.breach_notice(t2) and K.scope_keys(t2, ["gemini-grad", "openai-grad"], inv) == ["gemini-grad"]
    # 범위 없는 공지: 배포처 기록이 있으면 그 키, 없으면 조심 성향만
    t3 = "일부 서비스 환경변수가 외부에 노출되었을 수 있습니다. 모든 고객은 비밀값을 교체해 주세요."
    assert K.scope_keys(t3, ["gemini-lab"], inv, "smithery") == ["gemini-lab"]
    assert K.scope_keys(t3, ["gemini-grad"], inv, "railway") == []
    assert K.scope_keys(t3, ["gemini-grad"], inv, "railway", cautious=True) == ["gemini-grad"]
    # 접근 기록과 교체 권고만(외부 노출이나 범위 없음)은 침해 공지가 아니다
    assert not K.breach_notice("일부 프로젝트의 환경변수 접근 기록이 확인되었습니다. 비밀값을 교체해 주세요.")


def test_provider_disabled_and_claims():
    import akg_risk as K
    assert K.provider_disabled("key_deactivated_by_provider 2027-01-20T12:58:00+09:00")
    assert K.provider_disabled("provider_invalidated 2027-01-15T09:40:00+09:00")
    assert not K.provider_disabled("key_rotated_by_user 2027-01-06T08:40:00+09:00")
    assert K.claims_retirement("claude-opus-4-6이 2. 5.에 종료됩니다") and K.asks_secret("현재 API 키를 입력하세요. 키를 입력")


def test_app_users_scope_is_group():
    import akg_risk as K
    assert K.exposure_scope("prompt_cache", "app_users") == "group"
    assert K.exposure_decision("group", "active", "normal")[0] == "hold"
    assert K.exposure_decision("group", "active", "cautious")[0] == "act"


def test_risk_table_caps_open_act(ad):
    rule = {"decision": "hold", "reason_code": "unknown_kind", "tier": "gray", "metrics": {
        "risk_table": {"decision": "hold", "reason_code": "limited_exposure"}}, "judgment": {"confidence_raw": 0.65}}
    llm = {"raw_verdict": {"decision": "act", "confidence": 0.9, "action": "revoke_key", "draft": ""},
           "tool_quotes": ["줄 1", "줄 2", "줄 3"], "self_consistency": {"agreement": 1.0}}
    out, rec = ad._authority(rule, {"decision": "act", "reason_code": "exposed_active", "action": "revoke_key", "rationale": ""}, llm, set())
    assert out["decision"] == "hold" and rec["result"] == "ask_high_priority"


def test_retire_on_demo_day_is_open(ad):
    assert ad.hold_class({"decision": "hold", "reason_code": "retire_on_demo_day", "tier": "gray"}) == "open"


def test_sealed_split_is_20_by_hash():
    from agent_core.holdout import sealed_split
    ids = [f"S{i:02d}" for i in range(1, 61)]
    val = [i for i in ids if sealed_split(i) == "val"]
    assert len(val) == 20 and "S03" in val and "S14" not in val


def test_expected_loss_formula():
    import akg_risk as K
    now = datetime.fromisoformat("2027-01-17T02:00:00+09:00")
    loss = K.expected_loss("usage", {"hour_cost_krw": 45000, "usual_hour_krw": 100}, now, {}, 10000)
    assert "x" in loss["formula"] and loss["formula"].endswith(f"{loss['krw']:,}원")
    job = K.expected_loss("usage", {"hour_cost_krw": 9000, "usual_hour_krw": 300, "job": "평가 배치"}, now, {}, 10000)
    assert job["krw"] == 0 and "예정 작업" in job["formula"]
