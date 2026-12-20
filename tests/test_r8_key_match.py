"""8차: 키 대조 일반화(비밀값 후보 추출, 지문과 식별자와 끝 4자리 대조, 키 종류 가중치, 모르는 키 규칙 조건)."""
from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOM = ROOT / "domain" / "apikey_guard"
sys.path.insert(0, str(DOM))

import akg_secrets as SEC  # noqa: E402

_PK = "PRIVATE" + " KEY"  # 비밀값 검사 도구가 시험 파일의 가짜 PEM 을 경보로 잡지 않게 나눠 쓴다
PEM = (f"-----BEGIN {_PK}-----\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASCFAKEKc8wggSjAgEAAoIBAQC7xq2\n"
       f"Ab9Cd8Ef7Gh6Ij5Kl4Mn3Op2Qr1St0Uv9Wx8Yz7\n-----END {_PK}-----\n")
SA = {"type": "service_account", "project_id": "p1", "private_key_id": "0a1b2c3d4e5f60718293a4b5c6d7e8f901e4d1",
      "private_key": PEM, "client_email": "trainer@p1.iam.gserviceaccount.com", "client_id": "112233445566778899001"}
AKIA, AWS_SECRET = "AKIAFAKE2345ABCD6789", "wJalrXUtnFAKEK7MDENGbPxRfiCYzz12abCD9876"


def _shas(text: str) -> set[str]:
    return {c.get("sha256") for c in SEC.extract(text)["candidates"]}


@pytest.fixture(scope="module")
def ad():
    from agent_core.domain_loader import load_domain
    return load_domain("apikey_guard")


def test_service_account_json_plain_and_base64():
    for text in (json.dumps(SA, indent=2), base64.b64encode(json.dumps(SA).encode()).decode(),
                 "data:\n  credentials.json: " + base64.b64encode(json.dumps(SA).encode()).decode()):
        r = SEC.extract(text)
        assert r["kind"] == "service_account"
        assert SEC.sha(PEM) in {c["sha256"] for c in r["candidates"]}  # private_key PEM(줄바꿈 포함) 지문
        assert SA["private_key_id"][-4:] in {c["last4"] for c in r["candidates"]}


def test_pem_block_alone_matches_json_fingerprint():
    assert SEC.sha(PEM) in _shas("gist 본문\n" + PEM)


def test_access_key_pair_and_double_base64():
    pair = f"AWS_ACCESS_KEY_ID={AKIA} AWS_SECRET_ACCESS_KEY={AWS_SECRET}"
    for text in (pair, base64.b64encode(base64.b64encode(json.dumps(
            {"aws_access_key_id": AKIA, "aws_secret_access_key": AWS_SECRET}).encode())).decode()):
        r = SEC.extract(text)
        assert SEC.sha(AWS_SECRET) in {c["sha256"] for c in r["candidates"]}
        assert any(c["ident"] and c["sha256"] == SEC.sha(AKIA) for c in r["candidates"])
        assert r["kind"] == "cloud_access_key"


def test_sts_session_role_arn_and_expiry():
    st = {"Credentials": {"AccessKeyId": "ASIAFAKE2345ABCD6789", "SecretAccessKey": AWS_SECRET, "SessionToken": "IQoJ" + "a1B2" * 30,
                          "Expiration": "2027-02-05T15:00:00+09:00"},
          "AssumedRoleUser": {"Arn": "arn:aws:sts::210987654321:assumed-role/batch-runner/nightly"}}
    r = SEC.extract(json.dumps(st))
    assert r["kind"] == "sts_session" and r["expires_at"].startswith("2027-02-05")
    inv = {"role": {"key_id": "role", "role_arn": "arn:aws:iam::210987654321:role/batch-runner", "kind": "sts_role"}}
    assert SEC.match(r["candidates"], inv)["key_id"] == "role"


def test_match_statuses():
    inv = {"sa": {"key_id": "sa", "fingerprint_sha256": SEC.sha(PEM), "last4": "e4d1"},
           "aws": {"key_id": "aws", "access_key_id": AKIA, "last4": AWS_SECRET[-4:]}}
    assert SEC.match(SEC.extract(json.dumps(SA))["candidates"], inv)["status"] == "matched"
    assert SEC.match(SEC.extract(f"key {AKIA} denied")["candidates"], inv)["status"] == "identifier_only"
    other = SEC.extract("OPENAI_API_KEY=" + "sk-proj-" + "Zq8Rt5Yu6Io7Pa8Sd9Fg0Hj1Kl2Zx3Cv4Bn")
    assert SEC.match(other["candidates"], inv)["status"] == "no_match"  # 가리지 않은 값이 목록 어디와도 맞지 않음
    masked = SEC.extract("sk-ant-admin01-Xy...")
    assert SEC.match(masked["candidates"], inv, masked=masked["masked"])["status"] == "unmatchable"


def test_partial_mask_keeps_last4():
    r = SEC.extract("sk-admin-AbCd…Qz7k")
    inv = {"adm": {"key_id": "adm", "last4": "Qz7k", "kind": "admin"}}
    assert SEC.match(r["candidates"], inv, masked=r["masked"])["key_id"] == "adm"


def test_kind_weights_order():
    w = SEC.weight
    assert w("admin_key") > w("service_account") > w("project_key") > w("restricted_public_key")
    assert SEC.key_kind({"kind": "admin"}) == "admin_key" and SEC.key_kind({"kind": "iam_access_key"}) == "cloud_access_key"
    assert SEC.key_kind({"kind": "oauth_client"}) == "oauth_client_secret" and SEC.key_kind({"kind": "sts_role"}) == "sts_session"
    assert SEC.key_kind({"restrictions": {"application": "http_referrer", "apis": ["maps"]}}) == "restricted_public_key"
    for k in ("service_account", "oauth_client_secret", "cloud_access_key", "sts_session"):
        assert SEC.KIND_STEPS[k]["docs"] and SEC.KIND_STEPS[k]["steps"]


def test_redact_masks_structured_secret_in_other_fields(ad):
    p = ad.redact({"surface": "notebook", "context": "설정: " + json.dumps({"credentials": {"api_key": AWS_SECRET}})})
    assert AWS_SECRET not in json.dumps(p) and p["secret_candidates"]
    p2 = ad.redact({"surface": "x", "secret": json.dumps(SA)})
    assert PEM.strip() not in json.dumps(p2) and p2["secret_kind"] == "service_account"
    assert SEC.sha(PEM) in {c.get("sha256") for c in p2["secret_candidates"]}


def test_inventory_payload_untouched(ad):
    inv = {"keys": [{"key_id": "openai-proj-grad", "access_key_id": AKIA}], "deployments": [{"secrets": ["openai-proj-grad"]}]}
    assert ad.redact(inv) == inv


def test_dev2_rule_only_matches_new_kinds(tmp_path):
    from agent_core.holdout import run
    s = run("offline", "A", "rule", tmp_path, set_name="dev2")
    rows = [json.loads(x) for x in (tmp_path / "rule-offline-A" / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    codes = [((r.get("rule") or {}).get("reason_code")) for r in rows]
    assert codes.count("unknown_key_my_asset") == 1  # 키 목록에 정말 없는 키 1건만(7차 코드는 12건)
    assert codes.count("key_unverifiable") == 1
    matched = [r for r in rows if ((r.get("rule") or {}).get("metrics") or {}).get("key_id")]
    assert len(matched) >= 30
    assert s["decision_ok"] >= 19
