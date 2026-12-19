"""LangSmith 추적 설정: 키 파일이 있을 때만 켜지고, 보내기 전에 비밀값을 가린다."""
from agent_core import tracing


def _fake_key() -> str:
    return "sk-ant-" + "api03-" + "Qw7" * 12 + "ZzYy"  # 실행 중에만 조립하는 가짜 값


def test_mask_payload_hides_secret():
    k = _fake_key()
    out = tracing.mask_payload({"messages": [{"content": f"키 {k}"}], "n": 1})
    assert k not in str(out) and "[가림:" in str(out) and out["n"] == 1


def test_missing_key_file_keeps_tracing_off(tmp_path, monkeypatch):
    monkeypatch.delenv("LANGSMITH_API_KEY", raising=False)
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    assert tracing.load_env_file(tmp_path / "none.env") is False
    assert tracing.enabled() is False and tracing.setup() is None


def test_key_file_sets_standard_env(tmp_path, monkeypatch):
    for v in tracing.LS_VARS:
        monkeypatch.setenv(v, "")  # 시험 뒤 원래 값으로 되돌린다
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    f = tmp_path / "ls.env"
    dummy = "x" * 8  # 실제 키 형식이 아닌 자리표시
    f.write_text(f"LANGSMITH_API_KEY={dummy}\nLANGSMITH_TRACING=true\nLANGSMITH_PROJECT=p1\n", encoding="utf-8")
    assert tracing.load_env_file(f) is True
    assert tracing.enabled() is True


def test_record_meta_and_tags():
    rec = {"event_id": "E01", "profile": "A", "stage": "judge", "final": {"decision": "act", "reason_code": "suspected_abuse"},
           "arbitration": {"winner": "llm"}, "action": {"tool": "revoke_key", "approval": "reject"}}
    m = tracing.record_meta(rec)
    assert m["final_by"] == "llm" and m["decision"] == "act" and m["approval"] == "reject"
    assert "record:reject-learn" in tracing.record_tags(rec)
