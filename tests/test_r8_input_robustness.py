"""8차: 입력 견고성. 사건 종류별 payload 스키마와 입구 검사, 형식 불완전 사건의 미확정 경로, 사건 단위 격리,
dev와 holdout 사건에서 칸을 빼거나 바꾼 변형 사건 퍼징(hypothesis)."""
from __future__ import annotations

import copy
import glob
import json
import math
import os
import sys
import tempfile
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

ROOT = Path(__file__).resolve().parents[1]
DOM = ROOT / "domain" / "apikey_guard"
sys.path.insert(0, str(DOM))

import akg_schema as S  # noqa: E402

SETS = {"dev": DOM / "dev" / "events", "holdout": DOM / "holdout" / "events"}
CONTEXT = {"dev": ("DC1", "DC2"), "holdout": ("HC1", "HC2")}


def _load(d: Path) -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.json"))}


EVENTS = {name: _load(d) for name, d in SETS.items()}


def _write(d: Path, raw: dict) -> None:
    from agent_core.events import content_sha256
    raw = dict(raw)
    raw["content_sha256"] = content_sha256(raw["payload"])
    d.joinpath(f"{raw['id']}.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")


def _event(eid: str, seq: int, at: str, source: str, payload) -> dict:
    return {"id": eid, "at": at, "seq": seq, "source": source, "thread_key": eid, "item_key": eid, "revision": 1,
            "content_sha256": "", "payload": payload}


@pytest.fixture
def offline_env(monkeypatch):
    monkeypatch.setenv("KEYJIGI_JUDGE", "combined")
    monkeypatch.setenv("KEYJIGI_NO_RESPONSE", "pending")
    monkeypatch.setenv("CASE_AGENT", "0")
    monkeypatch.setenv("KEYJIGI_REFLECT_LLM", "0")


def _replay(ev_dir: Path, out: Path, name: str = "r", profile: str = "A") -> list[dict]:
    from agent_core.pipeline import Replayer
    rp = Replayer(profile_id=profile, mode="offline", events_dir=ev_dir, out_root=out, scenario=True, run_name=name)
    return rp.run()


def _with_context(d: Path, set_name: str) -> None:
    for c in CONTEXT[set_name]:
        _write(d, EVENTS[set_name][c])


# ---------- 스키마 ----------

def test_schema_accepts_every_committed_event():
    """dev, holdout, 기본 25건, 시나리오, 변형 세트의 원문은 모두 형식이 온전하다(기존 결과가 바뀌지 않는 근거)."""
    dirs = [DOM / "events", DOM / "dev" / "events", DOM / "holdout" / "events", DOM / "dev_variant" / "events"]
    dirs += [Path(p) for p in glob.glob(str(DOM / "scenarios" / "**" / "events"), recursive=True)]
    n = 0
    for d in dirs:
        for f in sorted(d.glob("*.json")):
            raw = json.loads(f.read_text(encoding="utf-8"))
            res = S.check(raw["source"], raw["payload"])
            assert not res["problems"] and not res["warnings"], (f.name, res)
            n += 1
    assert n >= 250


def test_schema_flags_missing_and_wrong_type():
    ok = EVENTS["dev"]["DC1"]["payload"]
    assert S.check("key_inventory", ok)["problems"] == []
    assert S.check("usage_snapshot", {"key_id": "k"})["problems"]                      # 필수 칸 없음
    bad = S.check("usage_snapshot", {"key_id": "k", "window_start": "어제", "window_end": "2027-01-01T01:00:00+09:00",
                                     "hour_cost_krw": "1,000", "requests": 1, "day_to_date_krw": 1, "server_requests": 0})
    assert any("window_start" in p for p in bad["problems"]) and any("hour_cost_krw" in p for p in bad["problems"])
    assert S.check("usage_snapshot", [1, 2])["problems"]                               # 객체가 아닌 payload
    assert S.check("deprecation_notice", {"model": "m", "retire_at": "2027-01-01", "repo": None,
                                          "matches": [{"kind": "code"}]})["problems"]   # 호출 위치 항목 칸 없음
    w = S.check("platform_notice", {"platform": "vercel", "subject": ["목록"]})
    assert not w["problems"] and w["warnings"]                                         # 선택 칸 타입은 경고만
    assert not S.check("brand_new_feed", {"x": 1})["known"]


def test_format_incomplete_is_open_hold_with_research(ad):
    rule = {"decision": "hold", "reason_code": "format_incomplete", "tier": "gray", "metrics": {"format_incomplete": ["x"]}}
    assert ad.hold_class(rule) == "open"
    assert ad.research_needed(rule)


@pytest.fixture(scope="module")
def ad():
    from agent_core.domain_loader import load_domain
    return load_domain("apikey_guard")


# ---------- 형식 불완전 사건의 미확정 경로 ----------

def test_missing_repo_in_deprecation_notice_does_not_stop_run(tmp_path, offline_env):
    """실제 사례: 모델 종료 공지에 repo 칸이 없어 adapter.issue_key 의 p['repo'] 에서 KeyError 로 실행 전체가 멈췄다."""
    ev_dir = tmp_path / "events"
    ev_dir.mkdir()
    _with_context(ev_dir, "dev")
    dep = next(e for e in EVENTS["dev"].values() if e["source"] == "deprecation_notice")
    broken = copy.deepcopy(dep)
    broken["payload"].pop("repo")
    _write(ev_dir, broken)
    after = copy.deepcopy(next(e for e in EVENTS["dev"].values() if e["source"] == "usage_snapshot"))
    after["at"], after["seq"] = "2099-01-01T00:00:00+09:00", 999
    _write(ev_dir, after)
    recs = {r["event_id"]: r for r in _replay(ev_dir, tmp_path / "out")}
    r = recs[dep["id"]]
    assert r["final"]["decision"] == "hold" and r["final"]["reason_code"] == "format_incomplete"
    assert r["input"]["format"]["incomplete"] and "필수 칸 없음: repo" in r["input"]["format"]["problems"]
    assert r["stage"] == "judge"                              # 회색 지대: 판단 에이전트로 간다
    assert r["research"]["source"] == "offline"               # 근거 조사(모델이 없으면 원문 칸 단서)
    assert r["final"]["judgment"]["confirm_question"]         # 모델이 없으면 보류와 확인 질문
    assert "형식이 불완전한 원문" in r["input"]["text"]
    assert recs[after["id"]]["stage"] != "event_failed"       # 다음 사건도 처리된다
    assert not any(x.get("event_failed") for x in recs.values())


def test_wrong_types_and_unknown_source_go_to_open_path(tmp_path, offline_env):
    ev_dir = tmp_path / "events"
    ev_dir.mkdir()
    _with_context(ev_dir, "dev")
    usage = copy.deepcopy(next(e for e in EVENTS["dev"].values() if e["source"] == "usage_snapshot"))
    usage["payload"]["hour_cost_krw"] = "삼만 원"
    usage["payload"]["window_start"] = 20270101
    _write(ev_dir, usage)
    key = usage["payload"]["key_id"]
    _write(ev_dir, _event("ZX1", 1, "2099-01-01T00:00:00+09:00", "shiny_new_feed",
                          {"key_id": [key], "surface": {"a": 1}, "visibility": ["public"], "note": f"{key} 키가 보임"}))
    _write(ev_dir, _event("ZX2", 2, "2099-01-01T01:00:00+09:00", "usage_snapshot", "원문이 글 한 줄"))
    recs = {r["event_id"]: r for r in _replay(ev_dir, tmp_path / "out")}
    assert recs[usage["id"]]["final"]["reason_code"] == "format_incomplete"
    assert recs["ZX1"]["input"]["format"]["unknown_source"] and recs["ZX1"]["stage"] == "judge"
    assert recs["ZX2"]["final"]["reason_code"] == "format_incomplete"
    assert not any(x.get("event_failed") for x in recs.values())


def test_rule_only_mode_holds_incomplete_event(tmp_path, offline_env, monkeypatch):
    monkeypatch.setenv("KEYJIGI_JUDGE", "rule")
    ev_dir = tmp_path / "events"
    ev_dir.mkdir()
    _with_context(ev_dir, "holdout")
    sec = copy.deepcopy(next(e for e in EVENTS["holdout"].values() if e["source"] == "secret_scan"))
    sec["payload"].pop("secret")
    _write(ev_dir, sec)
    r = {x["event_id"]: x for x in _replay(ev_dir, tmp_path / "out")}[sec["id"]]
    assert r["final"]["decision"] == "hold" and r["final"]["reason_code"] == "format_incomplete"
    assert r["final"]["judgment"]["confirm_question"]


# ---------- 사건 단위 격리 ----------

def test_one_event_exception_is_isolated(tmp_path, offline_env, monkeypatch):
    """사건 1건의 예외는 event_failed 로 남고 다음 사건으로 넘어간다. 실행 기록(run_meta)에 사건 번호가 남는다."""
    ev_dir = tmp_path / "events"
    ev_dir.mkdir()
    _with_context(ev_dir, "dev")
    picks = [e for e in EVENTS["dev"].values() if e["source"] == "usage_snapshot"][:3]
    for e in picks:
        _write(ev_dir, e)
    from agent_core.pipeline import Replayer
    real = Replayer.process
    boom = picks[1]["id"]

    def flaky(self, ev):
        rec = real(self, ev)  # 장부까지 쓴 뒤 터진다(반쯤 쓴 기록을 지우는지 본다)
        if ev.id == boom:
            raise RuntimeError("일부러 낸 오류")
        return rec
    monkeypatch.setattr(Replayer, "process", flaky)
    out = tmp_path / "out"
    recs = {r["event_id"]: r for r in _replay(ev_dir, out)}
    assert len(recs) == len(list(ev_dir.glob("*.json")))
    bad = recs[picks[1]["id"]]
    assert bad["event_failed"] and bad["stage"] == "event_failed" and bad["final"]["decision"] == "hold"
    assert bad["final"]["reason_code"] == "event_failed"
    assert not recs[picks[2]["id"]].get("event_failed")
    meta = json.loads((out / "r" / "run_meta.json").read_text(encoding="utf-8"))
    assert meta["event_failed"] == [picks[1]["id"]]


# ---------- 퍼징: dev 와 holdout 사건에서 칸을 빼거나 바꾼 변형 ----------

ODD = st.one_of(st.none(), st.booleans(), st.integers(-10**12, 10**12), st.floats(allow_nan=True, allow_infinity=True),
                st.text(max_size=12), st.lists(st.integers(), max_size=3), st.dictionaries(st.text(max_size=5), st.integers(), max_size=3),
                st.sampled_from(["", "2027-13-45", "2027-01-01", "2027-01-01T00:00:00", "none", "public", "active", "code"]))


@st.composite
def mutated_set(draw, set_name: str):
    evs = EVENTS[set_name]
    ids = sorted(k for k in evs if k not in CONTEXT[set_name])
    picks = draw(st.lists(st.sampled_from(ids), min_size=2, max_size=5, unique=True))
    # 맥락 원문(키 목록, 일정)도 가끔 망가뜨린다(뒤 사건이 지난 원문을 읽을 때 깨지지 않아야 한다)
    chosen = list(CONTEXT[set_name]) + picks
    out = []
    for eid in chosen:
        raw = copy.deepcopy(evs[eid])
        p = raw["payload"]
        n_ops = draw(st.integers(0 if eid in CONTEXT[set_name] else 1, 3))
        for _ in range(n_ops):
            if not isinstance(p, dict) or not p:
                break
            field = draw(st.sampled_from(sorted(p)))
            op = draw(st.sampled_from(["drop", "replace", "nested", "whole"]))
            if op == "drop":
                p.pop(field)
            elif op == "replace":
                p[field] = draw(ODD)
            elif op == "nested" and isinstance(p[field], list) and p[field]:
                i = draw(st.integers(0, len(p[field]) - 1))
                item = p[field][i]
                if isinstance(item, dict) and item:
                    k = draw(st.sampled_from(sorted(item)))
                    if draw(st.booleans()):
                        item.pop(k)
                    else:
                        item[k] = draw(ODD)
                else:
                    p[field][i] = draw(ODD)
            elif op == "whole" and draw(st.integers(0, 9)) == 0:
                p = draw(ODD)
                break
        raw["payload"] = p
        if draw(st.integers(0, 9)) == 0:  # 가끔 알 수 없는 source 이름
            raw["source"] = draw(st.sampled_from(["leak_watch", "billing_feed_v2", "", "unknown"]))
        out.append(raw)
    return out


def _fuzz_once(events: list[dict], set_name: str, judge: str, case_agent: str = "0", profile: str = "A") -> None:
    os.environ["KEYJIGI_JUDGE"] = judge
    os.environ["CASE_AGENT"] = case_agent  # 1 이면 사건 처리 에이전트(근거, 결과물)도 거친다
    with tempfile.TemporaryDirectory() as td:
        d = Path(td) / "events"
        d.mkdir()
        for e in events:
            _write(d, e)
        recs = _replay(d, Path(td) / "out", profile=profile)
        assert len(recs) == len(events)                                      # 실행이 멈추지 않았다
        assert all(r["final"]["decision"] in ("act", "hold", "ask", "silent") for r in recs)
        failed = [(r["event_id"], r.get("error"), r.get("error_where")) for r in recs if r.get("event_failed")]
        assert not failed, failed                                            # 격리에 기대지 않고 모두 처리했다
        for r in recs:
            fmt = (r.get("input") or {}).get("format") or {}
            if fmt.get("incomplete"):
                assert r["final"]["decision"] != "silent" or r["stage"] == "pregate"  # 형식 불완전은 조용히 묻히지 않는다


FUZZ = settings(max_examples=int(os.getenv("FUZZ_EXAMPLES", "30")), deadline=None,
                suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture, HealthCheck.data_too_large])


@FUZZ
@given(events=mutated_set("dev"), judge=st.sampled_from(["combined", "rule"]), case_agent=st.sampled_from(["0", "1"]),
       profile=st.sampled_from(["A", "B"]))
def test_fuzz_dev_mutations_never_stop_run(events, judge, case_agent, profile, offline_env):
    _fuzz_once(events, "dev", judge, case_agent, profile)


@FUZZ
@given(events=mutated_set("holdout"), judge=st.sampled_from(["combined", "rule"]), case_agent=st.sampled_from(["0", "1"]),
       profile=st.sampled_from(["A", "B"]))
def test_fuzz_holdout_mutations_never_stop_run(events, judge, case_agent, profile, offline_env):
    _fuzz_once(events, "holdout", judge, case_agent, profile)


def test_nan_and_inf_are_type_errors():
    assert not S.type_ok(math.nan, "num")
    assert not S.type_ok(math.inf, "num")
    assert S.type_ok(1.5, "num") and not S.type_ok(True, "num")
