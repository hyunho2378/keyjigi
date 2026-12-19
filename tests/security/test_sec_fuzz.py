"""퍼징(hypothesis): 마스킹, 비밀값 찾기, 웹훅 서명, 격리, 정책, 주소 검사, 커넥터 파서, Host 해석."""
from __future__ import annotations

import string

import yaml
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from conftest import ROOT
from agent_core.live.connectors.usage import AnthropicUsage, OpenAIUsage
from agent_core.masking import find_secrets, mask_text
from agent_core.security.egress import EgressBlocked, check_url
from agent_core.security.http_guard import host_ok, sign, verify_signature
from agent_core.security.llm_guard import DELIM, injection_signals, isolate_text, scan_output
from agent_core.security.policy import ActionPolicy

FAST = settings(max_examples=300, deadline=None, suppress_health_check=[HealthCheck.too_slow])
ALNUM = string.ascii_letters + string.digits
key_body = st.text(alphabet=ALNUM, min_size=93, max_size=93)
any_text = st.text(max_size=400)


@FAST
@given(prefix=any_text, suffix=any_text, body=key_body)
def test_mask_never_leaks_inserted_key(prefix, suffix, body):
    k = f"sk-ant-api03-{body}AA"
    out = mask_text(f"{prefix} {k} {suffix}")
    assert k not in out
    assert mask_text(out) == out  # 두 번 가려도 같다


@FAST
@given(any_text)
def test_find_secrets_total(text):
    for f in find_secrets(text):
        assert 0 <= f.start < f.end <= len(text) and len(f.value_sha256) == 64


@FAST
@given(secret=st.text(min_size=1, max_size=40), ts=st.integers(1_700_000_000, 1_900_000_000), body=st.binary(max_size=300),
       flip=st.integers(0, 299))
def test_signature_roundtrip_and_tamper(secret, ts, body, flip):
    sig = sign(secret, str(ts), body)
    assert verify_signature(secret, str(ts), body, sig, now=ts) == ""
    if body:
        i = flip % len(body)
        bad = body[:i] + bytes([body[i] ^ 1]) + body[i + 1:]
        assert verify_signature(secret, str(ts), bad, sig, now=ts) == "bad_signature"
    assert verify_signature(secret + "x", str(ts), body, sig, now=ts) == "bad_signature"


@FAST
@given(ts=st.text(max_size=30), sig=st.text(max_size=80), body=st.binary(max_size=50))
def test_signature_never_raises_on_garbage(ts, sig, body):
    assert verify_signature("k", ts, body, sig, now=1_800_000_000) in ("", "missing", "stale", "bad_signature")


@FAST
@given(any_text)
def test_isolation_removes_all_delimiters(text):
    out = isolate_text(text)
    assert not DELIM.search(out)
    injection_signals(text)
    scan_output(text)


@FAST
@given(st.text(alphabet=string.printable + "가나다＜＞", max_size=120))
def test_check_url_only_allows_exact_https_host(url):
    try:
        host = check_url(url, {"api.anthropic.com"})
    except EgressBlocked:
        return
    assert host == "api.anthropic.com" and url.lower().startswith("https://")


@FAST
@given(st.text(max_size=60))
def test_host_parser_total(h):
    ok = host_ok(h, set())
    if ok:
        name = h.strip().lower()
        assert any(name.startswith(x) for x in ("127.0.0.1", "localhost", "::1", "[::1]"))


_SPECS = yaml.safe_load((ROOT / "domain" / "apikey_guard" / "rules.yaml").read_text(encoding="utf-8"))["actions"]
_POLICY = ActionPolicy(_SPECS, lambda: {"gemini-prod", "grad-project"})


@FAST
@given(tool=st.sampled_from([s["name"] for s in _SPECS] + ["x"]),
       args=st.dictionaries(st.sampled_from(["provider", "key_id", "reason", "repo", "title", "branch", "body_path",
                                             "monthly_limit_krw", "zzz"]), st.one_of(st.text(max_size=60), st.integers()),
                            max_size=6))
def test_policy_total_and_closed(tool, args):
    d = _POLICY.check(tool, args)
    if d.allowed:
        spec = next(s for s in _SPECS if s["name"] == tool)
        assert set(args) == set(spec["params"]) and all(isinstance(v, str) for v in args.values())
        tp = spec.get("target_param")
        assert args[tp] in {"gemini-prod", "grad-project"}


bucket = st.fixed_dictionaries({
    "start_time": st.integers(1_700_000_000, 1_800_000_000), "end_time": st.integers(1_700_000_000, 1_800_000_000),
    "results": st.lists(st.dictionaries(st.sampled_from(["project_id", "model", "input_tokens", "output_tokens",
                                                         "num_model_requests", "amount"]),
                                        st.one_of(st.none(), st.integers(0, 10**9), st.text(max_size=10))), max_size=4)})


@FAST
@given(st.lists(bucket, max_size=5))
def test_openai_usage_parser_robust(buckets):
    try:
        rows = OpenAIUsage.parse_completions(buckets)
    except (ValueError, TypeError):
        return
    assert all(r["input"] >= 0 for r in rows)


abucket = st.fixed_dictionaries({
    "starting_at": st.sampled_from(["2026-12-19T00:00:00Z", "2026-12-19T01:00:00+00:00"]),
    "ending_at": st.sampled_from(["2026-12-19T01:00:00Z"]),
    "results": st.lists(st.dictionaries(st.sampled_from(["api_key_id", "model", "uncached_input_tokens", "output_tokens",
                                                         "cache_read_input_tokens", "cache_creation"]),
                                        st.one_of(st.none(), st.integers(0, 10**6), st.text(max_size=8))), max_size=4)})


@FAST
@given(st.lists(abucket, max_size=4))
def test_anthropic_usage_parser_robust(buckets):
    try:
        AnthropicUsage.parse_messages(buckets)
    except (ValueError, TypeError, AttributeError):
        pass
