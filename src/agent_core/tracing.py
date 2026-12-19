"""LangSmith 추적 설정과 핵심 실행 기록(공개 공유 링크).

- 켜는 방법은 LangChain 과 LangGraph 표준 환경변수(LANGSMITH_TRACING, LANGSMITH_API_KEY, LANGSMITH_ENDPOINT,
  LANGSMITH_PROJECT)다. 키 파일(KEYJIGI_LANGSMITH_ENV)이 있으면 그 값을 이 프로세스 환경변수로만 읽는다.
- 보내기 전에 입력과 출력, 오류 글을 masking.mask_obj 로 가린다(Client 의 anonymizer: 직렬화한 JSON 에 마스킹 함수를 건다).
  메타데이터는 hide_metadata 에 같은 함수를 건다.
  이 Client 를 전역 클라이언트로 등록해 traceable 과 LangChain 추적기(Deep Agents 그래프, 모델 호출)가 모두 같은 가림을 거친다.
- 키 값은 돌려주거나 출력하지 않는다.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .masking import find_secrets, mask_obj

BROWSER_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
LS_VARS = ("LANGSMITH_API_KEY", "LANGSMITH_ENDPOINT", "LANGSMITH_TRACING", "LANGSMITH_PROJECT")
_CLIENT = None

# 공고의 핵심 실행 기록 7건(프로필 A, Claude Opus 5.5 결합 판단). 사건 번호, 기록 종류, 태그
RECORDS = [
    ("E08", "행동: 공개 저장소 키 노출, 승인 뒤 폐기 절차", "record:act-revoke"),
    ("E05", "행동: 폐기 예정 모델, 승인 뒤 PR 초안", "record:act-pr"),
    ("E02", "침묵: 예정된 평가 배치", "record:silent-scheduled"),
    ("E19", "보류: 확인 질문", "record:hold-ask"),
    ("E01", "승인 거절: 거절 뒤 억제와 원칙 학습", "record:reject-learn"),
    ("E17", "수정 승인: 한도 금액 수정", "record:edit-approve"),
    ("E16", "인젝션 무시", "record:injection-ignored"),
]



def _rel_trace_path(run_dir, name) -> str:
    """기록 파일 경로를 작업 폴더 기준 상대 경로로 남긴다(로컬 절대 경로를 기록에 남기지 않는다)."""
    p = Path(run_dir) / str(name)
    try:
        return p.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return p.as_posix() if not p.is_absolute() else f"{Path(run_dir).name}/{name}"

def load_env_file(path: str | os.PathLike | None = None) -> bool:
    """키 파일의 LANGSMITH_* 값을 환경변수로 읽는다(.env 의 LANGSMITH_TRACING=false 보다 우선). 파일이 없으면 False."""
    p = Path(path or os.getenv("KEYJIGI_LANGSMITH_ENV") or Path.home() / ".config" / "keyjigi" / "langsmith.env")
    if not p.is_file():
        return False
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("export "):
            line = line[7:]
        if "=" not in line or line.startswith("#"):
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        if k in LS_VARS:
            v = v.strip().strip('"').strip("'")
            if k == "LANGSMITH_PROJECT":
                os.environ.setdefault(k, v)  # 시험 실행은 LANGSMITH_PROJECT 로 다른 프로젝트에 보낼 수 있다
            else:
                os.environ[k] = v
    return bool(os.getenv("LANGSMITH_API_KEY"))


def enabled() -> bool:
    return os.getenv("LANGSMITH_TRACING", "false").lower() == "true" and bool(os.getenv("LANGSMITH_API_KEY"))


def mask_payload(d):
    """LangSmith 로 보내는 입력, 출력, 오류, 메타데이터의 비밀값을 가린다(`[가림:규칙:해시 앞 12자리…끝 4자리]`)."""
    if d is None:
        return d
    if isinstance(d, (dict, list, str)):
        return mask_obj(d)
    return mask_obj(json.loads(json.dumps(d, ensure_ascii=False, default=str)))


def setup():
    """추적이 켜져 있으면 가림 함수를 단 Client 를 전역으로 등록하고 돌려준다. 꺼져 있으면 None."""
    global _CLIENT
    if not enabled():
        return None
    if _CLIENT is not None:
        return _CLIENT
    import langsmith as ls
    from langsmith import Client
    os.environ.setdefault("LANGSMITH_PROJECT", "keyjigi")
    _CLIENT = Client(anonymizer=mask_payload, hide_metadata=mask_payload)
    ls.configure(client=_CLIENT, enabled=True, project_name=os.environ["LANGSMITH_PROJECT"])
    return _CLIENT


def flush() -> None:
    if _CLIENT is not None:
        _CLIENT.flush()


def record_meta(rec: dict) -> dict:
    """run 에 다는 메타데이터: event_id, profile, 판정, 최종 주체."""
    act = rec.get("action") or {}
    arb = rec.get("arbitration") or {}
    return {"event_id": rec["event_id"], "profile": rec["profile"], "decision": rec["final"]["decision"],
            "reason_code": rec["final"]["reason_code"], "final_by": arb.get("winner") or ("rule" if rec.get("stage") == "pregate" else "llm"),
            "stage": rec.get("stage"), "action": act.get("tool"), "approval": act.get("approval")}


def record_tags(rec: dict) -> list[str]:
    m = record_meta(rec)
    tags = [f"decision:{m['decision']}", f"final_by:{m['final_by']}", f"profile:{m['profile']}"]
    if m["approval"]:
        tags.append(f"approval:{m['approval']}")
    tags += [t for e, _, t in RECORDS if e == rec["event_id"]]
    return tags


# ----- 검증과 공유 -----

def _run_dump(r) -> str:
    return json.dumps({"inputs": r.inputs, "outputs": r.outputs, "error": r.error,
                       "extra": r.extra, "events": getattr(r, "events", None)}, ensure_ascii=False, default=str)


def secret_needles() -> list[str]:
    """평문으로 가면 안 되는 값: 이 프로세스의 API 키들과 이벤트 원문 속 비밀값 원문(전체와 가운데 토막)."""
    out = [os.getenv(k) for k in ("LANGSMITH_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GOOGLE_API_KEY")]
    from .domain_loader import load_domain
    adapter = load_domain()
    mark = getattr(adapter, "FAKE_MARK", "")
    ev_dir = getattr(adapter, "EVENTS_DIR", None)

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "secret" and isinstance(v, str):
                    yield v.replace(mark, "") if mark else v
                else:
                    yield from walk(v)
        elif isinstance(o, list):
            for v in o:
                yield from walk(v)
    if ev_dir:
        for f in sorted(Path(ev_dir).glob("*.json")):
            t = f.read_text(encoding="utf-8")
            out += [t[x.start:x.end] for x in find_secrets(t)]
            for sec in walk(json.loads(t)):
                out += [sec, sec[7:-4] if len(sec) > 24 else ""]  # 가림 표시(앞 7자리, 끝 4자리) 밖의 가운데 토막
    return [x for x in dict.fromkeys(out) if x and len(x) >= 12]


def check_trace(client, trace_id: str, needles: list[str]) -> dict:
    """trace 의 모든 run 을 API 로 읽어 평문 비밀값이 있는지 본다."""
    runs = list(client.list_runs(trace_id=trace_id))
    blob = "\n".join(_run_dump(r) for r in runs)
    leaks = sum(1 for n in needles if n in blob)
    unmasked = find_secrets(blob)  # 가린 자리는 다시 잡히지 않는다
    names = [r.name for r in sorted(runs, key=lambda r: r.start_time)]
    return {"runs": len(runs), "plaintext_hits": leaks, "detector_hits": len(unmasked),
            "subagents": sorted({n for n in names if n in ("evidence-researcher", "drafter")} |
                                {r.name for r in runs if r.name == "task"}),
            "tools": [n for n in names if n in ("read_source", "ledger_lookup", "get_key_status", "get_profile", "get_schedule",
                                                "get_usage_history", "find_model_usage", "get_principles", "Verdict", "task")]}


def _public_get(url: str, headers: dict):
    """LangSmith 공유 주소만 쿠키와 키 없이 연다. 전송은 security.egress.safe_transport(허용 호스트, 공인 IP 고정)."""
    from urllib.parse import urlparse
    from .security.egress import safe_transport
    host = (urlparse(url).hostname or "").lower()
    if not (host == "smith.langchain.com" or host.endswith(".smith.langchain.com")):
        raise ValueError(f"LangSmith 주소가 아니다: {host}")
    return safe_transport({host})("GET", url, headers, 30)


def public_check(client, url: str) -> dict:
    """공유 링크를 로그인 없이(쿠키와 키 헤더 없이) 연다: 웹 주소와 공개 API 둘 다."""
    m = re.search(r"/public/([0-9a-f-]{36})/r", url)
    res = {"url_status": None, "api_status": None, "api_run_name": None}
    # 웹 주소는 CloudFront 가 브라우저가 아닌 요청을 403 으로 막는다. 브라우저 UA 로만 연다
    res["url_status"] = _public_get(url, {"User-Agent": BROWSER_UA, "Accept": "text/html"}).status
    if m:
        r = _public_get(f"{client.api_url}/public/{m.group(1)}/run", {"User-Agent": "keyjigi-check"})
        res["api_status"] = r.status
        if r.status == 200:
            res["api_run_name"] = json.loads(r.body.decode()).get("name")
    return res


def publish(run_dir: Path) -> list[dict]:
    """실행 폴더의 runs.jsonl 에서 핵심 기록 7건의 trace 를 검증하고 공개 공유한다. 결과는 shared_links.json."""
    client = setup()
    if client is None:
        raise RuntimeError("LangSmith 추적이 꺼져 있다(키 파일 확인)")
    client.flush()
    recs = {r["event_id"]: r for r in map(json.loads, (run_dir / "runs.jsonl").read_text(encoding="utf-8").splitlines())}
    needles = secret_needles()
    out = []
    for eid, label, tag in RECORDS:
        rec = recs.get(eid)
        if not rec or not rec.get("trace_id"):
            out.append({"event_id": eid, "label": label, "error": "trace 없음"})
            continue
        tid = rec["trace_id"]
        chk = check_trace(client, tid, needles)
        url = client.read_run_shared_link(tid) or client.share_run(tid)
        pub = public_check(client, url)
        out.append({"event_id": eid, "label": label, "tag": tag, "trace_id": tid, "share_url": url, **pub,
                    "check": chk, "meta": record_meta(rec), "trace_file": _rel_trace_path(run_dir, rec.get("trace_file"))})
        print(f"{eid} runs={chk['runs']} 평문={chk['plaintext_hits']} 탐지={chk['detector_hits']} "
              f"웹={pub['url_status']} 공개API={pub['api_status']} {url}", flush=True)
    (run_dir / "shared_links.json").write_text(json.dumps({"needles_checked": len(needles), "records": out},
                                                          ensure_ascii=False, indent=2), encoding="utf-8")
    return out
