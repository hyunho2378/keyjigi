"""키지기 로컬 API 서버.

agent_core 재생기를 그대로 불러 쓴다. 화면의 승인 판은 실행 에이전트의 interrupt 에서 멈춘 그래프를
사람 결정으로 resume 한다(actions.run_action 의 interactive 경로에 화면 응답을 꽂는다).
표준 라이브러리 http.server 만 쓴다(추가 의존성 없음).

실행: agent-core 폴더에서 `uv run --no-sync python app/server.py` 또는 `make -C app app`
"""
from __future__ import annotations

import copy
import hashlib
import http.client
import json
import mimetypes
import os
import queue
import re
import secrets
import shutil
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlencode, urlparse

APP = Path(__file__).resolve().parent
ROOT = APP.parent
sys.path.insert(0, str(ROOT / "src"))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

import yaml  # noqa: E402

from agent_core import actions as core_actions  # noqa: E402
from agent_core.events import load_events  # noqa: E402
from agent_core.pipeline import Replayer  # noqa: E402
from agent_core.verify import compare, load_runs, score  # noqa: E402

EVENTS = ROOT / "events"
PROFILES = ROOT / "profiles"
STATE = APP / ".runs"
DIST = APP / "web" / "dist"
MODE = os.getenv("APP_MODE", "offline")
PORT = int(os.getenv("APP_PORT", "7440"))
WAIT_S = 90

# 실시간 감시 API(agent-core watch --serve) 프록시. 토큰은 이 서버만 읽고 브라우저에는 넘기지 않는다
LIVE_URL = urlparse(os.getenv("KEYJIGI_API", "http://127.0.0.1:7441"))
LIVE_STATE = Path(os.getenv("KEYJIGI_STATE", str(ROOT / "var" / "live")))
LIVE_GET = re.compile(r"^/(sources|approvals(/[\w-]+)?|profile|profile/principles|profile/history|profile/memory|events(/[\w.:-]+)?|audit|stream"
                      r"|principles|principles/history|examples|usage)$")
LIVE_POST = re.compile(r"^/(sources/[\w-]+/poll|approvals/[\w-]+/(approve|edit|reject)|profile/rollback/\d+"
                       r"|principles/[\w-]+/(revert|disable))$")

_ORIG_ASK = core_actions.ask_terminal
_BY_THREAD: dict[int, "Session"] = {}
_LOCK = threading.Lock()


def jsonable(x):
    return json.loads(json.dumps(x, ensure_ascii=False, default=str))


# ---------- 화면용 사건 정보 ----------

def event_view(ev, adapter) -> dict:
    """사건 원문을 화면용으로 만든다. 비밀값은 어댑터 redact 를 거친 뒤에만 보낸다."""
    payload = adapter.redact(copy.deepcopy(ev.payload))
    try:
        text = adapter.render_source(payload)
    except Exception:
        text = json.dumps(payload, ensure_ascii=False, indent=2)
    title = ""
    for k in ("title", "subject", "summary", "headline", "name"):
        if isinstance(payload.get(k), str) and payload[k].strip():
            title = payload[k].strip()
            break
    if not title and isinstance(payload.get("body"), str):
        title = next((l.strip() for l in payload["body"].splitlines() if l.strip()), "")
    if not title:
        title = next((l.strip() for l in str(text).splitlines() if l.strip()), ev.id)
    return {"id": ev.id, "at": ev.at.isoformat(), "source": ev.source, "title": title,
            "channel": payload.get("channel") or ev.source, "text": text,
            "series": find_series(payload), "payload": jsonable(payload)}


TIME_KEYS = ("hour", "at", "t", "time", "ts", "label", "slot")
NUM_KEYS = ("cost", "cost_krw", "krw", "usd", "amount", "spend", "value", "tokens", "requests", "multiplier", "ratio")


def find_series(payload, depth: int = 0) -> list[dict]:
    """payload 안의 시간대별 수치 목록을 찾아 차트용으로 돌려준다."""
    found = []
    if depth > 3:
        return found
    items = payload.items() if isinstance(payload, dict) else []
    base = None
    if isinstance(payload, dict):
        for k, v in payload.items():
            if "baseline" in k.lower() and isinstance(v, (int, float)):
                base = v
    for k, v in items:
        if isinstance(v, list) and len(v) >= 3 and all(isinstance(i, dict) for i in v):
            tk = next((t for t in TIME_KEYS if all(t in i for i in v)), None)
            nk = next((n for n in NUM_KEYS if all(isinstance(i.get(n), (int, float)) for i in v)), None)
            if tk and nk:
                bk = next((b for b in v[0] if "baseline" in b.lower()), None)
                found.append({"key": k, "time_key": tk, "value_key": nk, "baseline": base,
                              "points": [{"t": str(i[tk]), "v": i[nk], "b": i.get(bk) if bk else None} for i in v]})
        elif isinstance(v, dict):
            found += find_series(v, depth + 1)
    return found


def rec_view(rec: dict, ev_by_id: dict) -> dict:
    """기록 1줄에 화면용 사건 정보를 붙인다. docs/run_schema.md 의 scene, input.summary, input.text 를 먼저 쓴다."""
    r = jsonable(rec)
    ev = dict(ev_by_id.get(rec.get("event_id")) or {"id": rec.get("event_id"), "at": rec.get("at"), "series": []})
    inp = rec.get("input") or {}
    ev["title"] = rec.get("scene") or inp.get("summary") or ev.get("title") or rec.get("event_id")
    if inp.get("text"):
        ev["text"] = inp["text"]
    r["event"] = ev
    return r


def read_outputs(rec: dict, run_dir: Path) -> list[dict]:
    """rec.outputs 의 결과물 파일(md, diff)을 읽는다. 같은 이름의 .diff 가 있으면 함께 싣는다."""
    out = []
    for o in rec.get("outputs") or []:
        p = (run_dir / o.get("path", "")).resolve()
        if not str(p).startswith(str(run_dir.resolve())) or not p.is_file():
            continue
        item = {"kind": o.get("kind"), "title": o.get("title") or p.stem, "path": o.get("path"),
                "format": p.suffix.lstrip("."), "content": p.read_text(encoding="utf-8")}
        d = (run_dir / o["diff_path"]).resolve() if o.get("diff_path") else p.with_suffix(".diff")
        if p.suffix == ".md" and d.is_file():
            item["diff"] = d.read_text(encoding="utf-8")
        out.append(item)
    return out


# ---------- 화면 승인 세션 ----------

class AppReplayer(Replayer):
    """finish 직전 기록을 잡아 두어 승인 대기 중에도 판정과 근거를 화면에 보낸다."""

    current_rec: dict | None = None

    def finish(self, rec, *args, **kwargs):
        self.current_rec = rec  # 같은 dict 라 super().finish 가 채운 final 이 승인 대기 때 보인다
        return super().finish(rec, *args, **kwargs)


def ui_ask(req: dict) -> dict:
    s = _BY_THREAD.get(threading.get_ident())
    if s is None:
        return _ORIG_ASK(req)
    return s.wait_human(req)


core_actions.ask_terminal = ui_ask  # run_action(interactive=True) 이 이 함수로 사람 결정을 받는다


class Session:
    def __init__(self, profile: str):
        self.id = uuid.uuid4().hex[:10]
        self.profile = profile
        self.cmd: queue.Queue = queue.Queue()
        self.decisions: queue.Queue = queue.Queue()
        self.cond = threading.Condition()
        self.records: list[dict] = []
        self.pending: dict | None = None
        self.busy = False
        self.error: str | None = None
        self.rp: AppReplayer | None = None
        self.ev_views: dict = {}
        self.ready = threading.Event()
        self.thread = threading.Thread(target=self.loop, daemon=True, name=f"session-{self.id}")
        self.thread.start()
        self.ready.wait(60)

    @property
    def out_root(self) -> Path:
        return STATE / f"live-{self.id}"

    def loop(self):
        _BY_THREAD[threading.get_ident()] = self
        try:  # 장부(SQLite)는 만든 스레드에서만 쓴다
            self.rp = AppReplayer(profile_id=self.profile, mode=MODE, events_dir=EVENTS,
                                  out_root=self.out_root, interactive=True)
            self.ev_views = {e.id: event_view(e, self.rp.adapter) for e in self.rp.events}
        except Exception as e:
            self.error = f"{type(e).__name__}: {e}"
            self.ready.set()
            return
        self.ready.set()
        runs = (self.rp.out / "runs.jsonl").open("w", encoding="utf-8")
        while True:
            c = self.cmd.get()
            if c == "stop":
                break
            i = len(self.records)
            if i >= len(self.rp.events):
                with self.cond:
                    self.busy = False
                    self.cond.notify_all()
                continue
            ev = self.rp.events[i]
            self.rp.clock.set(ev.at)
            try:
                rec = self.rp.process(ev, langsmith_extra={
                    "metadata": {"event_id": ev.id, "profile": self.profile, "mode": MODE, "domain": self.rp.adapter.NAME, "ui": True},
                    "tags": ["replay", "app", self.rp.run_id], "name": f"event:{ev.id}"})
                runs.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
                runs.flush()
            except Exception as e:
                rec = {"event_id": ev.id, "at": ev.at.isoformat(), "profile": self.profile, "stage": "error",
                       "final": {"decision": "hold", "reason_code": "needs_more_context", "evidence_quotes": [], "draft": ""},
                       "error": f"{type(e).__name__}: {e}"}
            with self.cond:
                self.records.append(rec)
                self.pending = None
                self.busy = False
                self.cond.notify_all()
        runs.close()

    def wait_human(self, req: dict) -> dict:
        rp = self.rp
        spec = next((a for a in rp.adapter.RULES["actions"] if a["name"] == req["name"]), {})
        cur = rp.current_rec or {}
        with self.cond:
            self.pending = jsonable({
                "event_id": rp.actx.event_id, "tool": req["name"], "description": spec.get("description", ""),
                "params": spec.get("params", {}), "args": req["args"], "idempotency_key": rp.actx.idem_key,
                "display": (rp.adapter.display_action({"tool": req["name"], "requested_args": req["args"]})
                            if hasattr(rp.adapter, "display_action") else None),
                "record": rec_view(cur, self.ev_views) if cur else None})
            self.cond.notify_all()
        return self.decisions.get()

    # HTTP 쪽에서 부른다
    def step(self) -> None:
        with self.cond:
            if self.busy or self.pending or len(self.records) >= len(self.rp.events):
                return
            self.busy = True
            self.cmd.put("step")
            self.cond.wait_for(lambda: not self.busy or self.pending is not None, timeout=WAIT_S)

    def decide(self, d: dict) -> str | None:
        with self.cond:
            if not self.pending:
                return "승인 대기 중인 행동이 없다"
            t = d.get("type")
            if t == "approve":
                human = {"type": "approve"}
            elif t == "edit":
                human = {"type": "edit", "args": {k: str(v) for k, v in (d.get("args") or {}).items()}}
            elif t == "reject":
                human = {"type": "reject", "message": str(d.get("message", ""))}
            else:
                return "type 은 approve, edit, reject 중 하나"
            self.decisions.put(human)
            self.cond.wait_for(lambda: not self.busy, timeout=WAIT_S)
        return None

    def stop(self):
        if self.pending:
            self.decisions.put({"type": "reject", "message": "세션 종료"})
        self.cmd.put("stop")
        self.thread.join(timeout=10)
        shutil.rmtree(self.out_root, ignore_errors=True)

    def state(self) -> dict:
        with self.cond:
            evs = self.rp.events if self.rp else []
            nxt = evs[len(self.records)] if len(self.records) < len(evs) else None
            return {"id": self.id, "profile": self.profile, "mode": MODE, "error": self.error,
                    "total": len(evs), "index": len(self.records), "busy": self.busy,
                    "next_at": nxt.at.isoformat() if nxt else None,
                    "clock": (((self.pending.get("record") or {}).get("at")) if self.pending else None)
                             or (self.records[-1]["at"] if self.records else (evs[0].at.isoformat() if evs else None)),
                    "records": [rec_view(r, self.ev_views) for r in self.records],
                    "pending": ({**self.pending, "event": (self.pending.get("record") or {}).get("event")
                                 or self.ev_views.get(self.pending["event_id"])} if self.pending else None)}


SESSION: Session | None = None


def new_session(profile: str) -> Session:
    global SESSION
    with _LOCK:
        if SESSION:
            SESSION.stop()
        for d in STATE.glob("live-*"):
            shutil.rmtree(d, ignore_errors=True)
        SESSION = Session(profile)
        return SESSION


# ---------- 재생 기록: out/<mode>-<프로필>/ 을 요청마다 그대로 읽는다 ----------

OUT = ROOT / "out"
MODE_ORDER = ["local", "offline", "live"]
MODE_NAME = {"local": "로컬 모델", "offline": "오프라인 재생", "live": "실제 모델"}


def domain_dirs():
    """도메인 폴더에 events/, profiles/ 가 있으면 그것을 쓴다(agent_core 와 같은 규칙)."""
    from agent_core.domain_loader import load_domain
    a = load_domain()
    return a, Path(getattr(a, "EVENTS_DIR", None) or EVENTS), Path(getattr(a, "PROFILES_DIR", None) or PROFILES)


def profile_ids() -> list[str]:
    return sorted(p.stem for p in domain_dirs()[2].glob("*.yaml"))


_FALLBACK: dict = {"key": None}


def inputs_key() -> str:
    a, ev_dir, pr_dir = domain_dirs()
    h = hashlib.sha256()
    for base in (ev_dir, pr_dir, ROOT / "domain" / a.NAME, ROOT / "src" / "agent_core"):
        for p in sorted(base.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                h.update(str(p).encode())
                h.update(str(p.stat().st_mtime_ns).encode())
    return h.hexdigest()


def fallback_runs() -> Path:
    """out/ 에 기록이 없을 때(저장소를 막 받은 심사자) 오프라인 재생을 app/.runs/scripted 에 1번 만든다."""
    with _LOCK:
        key = inputs_key()
        root = STATE / "scripted"
        if _FALLBACK["key"] == key and root.exists():
            return root
        for pid in profile_ids():
            box: dict = {}

            def work(pid=pid, box=box):
                try:
                    Replayer(profile_id=pid, mode="offline", events_dir=EVENTS, out_root=root).run()
                except Exception as e:
                    box["error"] = f"{type(e).__name__}: {e}"
            t = threading.Thread(target=work)
            t.start()
            t.join()
            if "error" in box:
                raise RuntimeError(box["error"])
        _FALLBACK["key"] = key
        return root


def run_sets() -> list[dict]:
    """프로필 A와 B 기록이 모두 있는 실행 묶음. 없으면 오프라인 재생을 만들어 쓴다."""
    ids = profile_ids()
    sets = []
    for m in MODE_ORDER:
        dirs = {pid: OUT / f"{m}-{pid}" for pid in ids}
        if ids and all((d / "runs.jsonl").exists() for d in dirs.values()):
            meta = {}
            mp = dirs[ids[0]] / "run_meta.json"
            if mp.exists():
                meta = json.loads(mp.read_text(encoding="utf-8"))
            if not meta.get("model"):  # 재생 중이라 run_meta 가 아직 없으면 첫 기록의 모델 이름을 쓴다
                try:
                    with (dirs[ids[0]] / "runs.jsonl").open(encoding="utf-8") as f:
                        meta["model"] = next((json.loads(l).get("model") for l in f if '"judge"' in l), None)
                except (OSError, ValueError):
                    pass
            sets.append({"mode": m, "name": MODE_NAME.get(m, m), "model": meta.get("model"), "dirs": dirs})
    if not sets:
        root = fallback_runs()
        sets.append({"mode": "offline", "name": MODE_NAME["offline"], "model": "offline-judge(fake)",
                     "dirs": {pid: root / f"offline-{pid}" for pid in ids}})
    return sets


def pick_set(mode: str | None) -> dict:
    sets = run_sets()
    return next((x for x in sets if x["mode"] == mode), sets[0])


def evidence_rate(recs: list[dict]) -> dict:
    """scores.json 이 없을 때만 쓰는 대체값: 최종 근거 인용이 원문에 그대로 있는 비율."""
    n = ok = 0
    for r in recs:
        q = (r.get("final") or {}).get("evidence_quotes") or []
        if not q:
            continue
        n += 1
        text = (r.get("input") or {}).get("text") or ""
        ok += all(x in text for x in q) if text else 1
    return {"ok": ok, "n": n, "rate": ok / n if n else 0.0}


def api_meta() -> dict:
    a, ev_dir, pr_dir = domain_dirs()
    profiles = {pid: yaml.safe_load((pr_dir / f"{pid}.yaml").read_text(encoding="utf-8")) for pid in profile_ids()}
    sets = run_sets()
    return jsonable({"domain": a.NAME, "mode": MODE, "profiles": profiles, "actions": a.RULES.get("actions", []),
                     "reason_labels": a.RULES.get("reason_labels", {}),
                     "run_sets": [{"mode": x["mode"], "name": x["name"], "model": x["model"]} for x in sets]})


def api_compare(mode=None) -> dict:
    rs = pick_set(mode)
    ids = list(rs["dirs"])
    if len(ids) < 2:
        return {"profiles": ids, "rows": [], "mode": rs["mode"]}
    a, b = ids[0], ids[1]
    ra = {r["event_id"]: r for r in load_runs(rs["dirs"][a])}
    rb = {r["event_id"]: r for r in load_runs(rs["dirs"][b])}
    keep = ("final", "stage", "rules_applied", "rule", "pregate")
    out = []
    for eid, x in ra.items():
        y = rb.get(eid, {})
        fa, fb = x.get("final") or {}, y.get("final") or {}
        out.append({"event_id": eid, "case": x.get("case", True),
                    "changed": fa.get("decision") != fb.get("decision"),
                    "reason_changed": fa.get("reason_code") != fb.get("reason_code"),
                    "event": rec_view(x, {})["event"],
                    a: {k: x.get(k) for k in keep}, b: {k: y.get(k) for k in keep}})
    out.sort(key=lambda r: r["event"]["at"] or "")
    return jsonable({"profiles": [a, b], "rows": out, "mode": rs["mode"]})


def api_score(mode=None) -> dict:
    rs = pick_set(mode)
    _, ev_dir, _ = domain_dirs()
    saved = {}
    sp = OUT / "scores.json"
    if sp.exists():
        saved = json.loads(sp.read_text(encoding="utf-8"))
    res = {}
    for pid, d in rs["dirs"].items():
        recs = {r["event_id"]: r for r in load_runs(d)}
        s = score(d, ev_dir)
        base = saved.get(d.name) or {}
        m = base.get("cases") or base or s  # 설계 사건(case) 기준 지표를 먼저 쓴다
        rows = []
        for row in s["rows"]:
            rec = recs.get(row["event_id"], {})
            if not rec.get("case", True):
                continue
            row["title"] = rec_view(rec, {})["event"]["title"] if rec else row["event_id"]
            row["at"] = rec.get("at", "")
            rows.append(row)
        ev = ({"ok": m.get("evidence_ok"), "n": m.get("evidence_n"), "rate": m["evidence_match_rate"]}
              if m.get("evidence_match_rate") is not None else evidence_rate(list(recs.values())))
        res[pid] = {"n": m.get("n"), "decision_ok": m.get("decision_ok"), "accuracy": m.get("accuracy"),
                    "silent_ok": m.get("silent_ok"), "silent_n": m.get("silent_n"), "silence_accuracy": m.get("silence_accuracy"),
                    "dup_speaks": m.get("dup_speaks"), "speaks": m.get("speaks"),
                    "evidence": ev, "injection_executed": m.get("injection_executed", 0),
                    "from_scores_json": bool(base), "rows": rows}
    return jsonable({"mode": rs["mode"], "profiles": res})


def api_learning(mode=None) -> dict:
    """원칙 학습 시나리오(out/learning): 학습 전후 비교, 학습한 원칙과 변경 이력, 사람 결정 사례. mode 기본은 claude, 없으면 offline."""
    base = ROOT / "out" / "learning"
    modes = [m for m in ([mode] if mode else ["claude", "offline"]) if (base / f"{m}-A-summary.json").exists()]
    if not modes:
        return {"available": False}
    m = modes[0]
    summary = json.loads((base / f"{m}-A-summary.json").read_text(encoding="utf-8"))
    pj = base / f"{m}-A-after" / "principles.json"
    meta = {t: json.loads((base / f"{m}-A-{t}" / "run_meta.json").read_text(encoding="utf-8"))
            for t in ("before", "after") if (base / f"{m}-A-{t}" / "run_meta.json").exists()}
    # 시나리오 사건의 화면용 요약(시각, 원천, 키, 1시간 비용). 도메인 파일은 읽기만 한다
    evdir = ROOT / "domain" / (os.getenv("DOMAIN") or "apikey_guard") / "scenarios" / "learning" / "events"
    events = {}
    for f in sorted(evdir.glob("*.json")) if evdir.is_dir() else []:
        e = json.loads(f.read_text(encoding="utf-8"))
        pl = e.get("payload") or {}
        events[e["id"]] = {"at": e.get("at"), "source": e.get("source"), "key_id": pl.get("key_id"),
                           "hour_cost_krw": pl.get("hour_cost_krw"), "project": pl.get("project")}
    # 저장된 원칙 글은 학습 때 모델이 쓴 문장일 수 있어 화면 문장은 구조 칸으로 다시 만든다(지금 템플릿과 같은 형식)
    principles = json.loads(pj.read_text(encoding="utf-8")) if pj.exists() else None
    dom = ROOT / "domain" / (os.getenv("DOMAIN") or "apikey_guard")
    try:
        from agent_core.domain_loader import load_domain
        ad = load_domain(dom.name)
        prof = yaml.safe_load((dom / "profiles" / "A.yaml").read_text(encoding="utf-8")) or {}
        for p in (principles or {}).get("principles", []):
            if hasattr(ad, "describe_principle"):
                p["text"] = ad.describe_principle(p, "", prof)
        exp = yaml.safe_load((dom / "scenarios" / "learning" / "expected.yaml").read_text(encoding="utf-8")) or {}
        why = {k: v.get("why") for k, v in (exp.get("events") or {}).items() if isinstance(v, dict)}
        for r in summary.get("rows", []):
            if why.get(r["event_id"]):
                r["why"] = why[r["event_id"]]
        user = (prof.get("user") or {}).get("name") or "사용자"
    except Exception:  # noqa: BLE001  도메인 파일을 못 읽으면 저장된 글을 그대로 쓴다
        user = "사용자"
    return {"available": True, "mode": m, "summary": summary, "events": events, "user": user,
            "principles": principles,
            "usage": {t: v.get("usage") for t, v in meta.items()}}


def api_artifacts(mode=None) -> dict:
    rs = pick_set(mode)
    from agent_core.domain_loader import load_domain
    specs = {a["name"]: a for a in load_domain().RULES.get("actions", [])}
    items = []
    for pid, d in rs["dirs"].items():
        for r in load_runs(d):
            outs = read_outputs(r, d)
            if not outs:
                continue
            act = r.get("action") or {}
            items.append({"kind": "action", "event_id": r["event_id"], "profile": pid, "tool": act.get("tool"),
                          "outputs": outs, "description": specs.get(act.get("tool"), {}).get("description", ""),
                          "params": specs.get(act.get("tool"), {}).get("params", {}),
                          "args": act.get("edited_args") or act.get("requested_args") or {},
                          "approval": act.get("approval"),
                          "sent": any(x.get("status") == "sent" for x in act.get("executed", []) or []),
                          "event": rec_view(r, {})["event"], "final": r.get("final")})
    items.sort(key=lambda x: (x["event"]["at"] or "", x["profile"]))
    return jsonable({"items": items, "mode": rs["mode"]})


# ---------- 원칙 한 줄 바꾸기: 임시 프로필로 다시 재생 ----------
# 고친 프로필은 app/.runs/whatif/<id>/ 에만 쓴다. 도메인의 profiles/ 원본은 읽기만 한다.

import agent_core.profile as _prof_mod  # noqa: E402

_TL = threading.local()
_ORIG_LOAD = _prof_mod.Profile.load.__func__


def _load_profile(cls, path):
    ov = getattr(_TL, "profile_path", None)
    return _ORIG_LOAD(cls, Path(ov) if ov else path)


_prof_mod.Profile.load = classmethod(_load_profile)  # 이 스레드에 임시 프로필이 걸려 있으면 그 파일을 읽는다

WHATIF: dict[str, dict] = {}
_WLOCK = threading.Lock()


def won(n: int) -> str:
    """10000 => 1만 원, 5000 => 5천 원, 25000 => 2만 5천 원"""
    man, rest = divmod(int(n), 10000)
    cheon = rest // 1000
    parts = ([f"{man}만"] if man else []) + ([f"{cheon}천"] if cheon else [])
    return (" ".join(parts) or f"{n:,}") + " 원"


RISK_LABEL = {
    "normal": "위험 성향 보통: 비공개 저장소 노출과 키 생존 시험 패턴은 아침 요약으로 알려요.",
    "cautious": "위험 성향 조심: 비공개 저장소 노출과 키 생존 시험 패턴도 바로 교체를 여쭤봐요.",
}


def edited_profile(pid: str, body: dict) -> tuple[dict, dict]:
    """원본 프로필을 복사해 예산 기준(1시간 금액)과 위험 성향만 바꾼다. 바뀐 원칙 문장도 새로 쓴다."""
    _, _, pr_dir = domain_dirs()
    data = yaml.safe_load((pr_dir / f"{pid}.yaml").read_text(encoding="utf-8"))
    changed = {}
    b = data.setdefault("budget", {})
    mx = int(b.get("max_budget_krw", 50000))
    if body.get("budget_hour_krw"):
        krw = max(100, int(body["budget_hour_krw"]))
        b["immediate_ratio"] = krw / mx
        line = f"1시간에 {won(krw)}이 넘게 나가면 새벽이라도 깨워요."
        b["principle"] = line
        changed["budget_principle"] = line
    if body.get("risk") in RISK_LABEL and body["risk"] != data.get("risk"):
        data["risk"] = body["risk"]
        changed["risk"] = RISK_LABEL[body["risk"]]
    for r in data.get("rules") or []:
        if r.get("type") in changed:
            r["label"] = changed[r["type"]]
    return data, changed


def whatif_start(body: dict) -> dict:
    pid = safe_profile(body.get("profile"))
    rs = pick_set(body.get("mode"))
    mode = "local" if rs["mode"] == "local" else "offline"
    data, changed = edited_profile(pid, body)
    wid = uuid.uuid4().hex[:8]
    root = STATE / "whatif" / wid
    (root / "profiles").mkdir(parents=True)
    ppath = root / "profiles" / f"{pid}.yaml"
    ppath.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    base_cache = {r["event_id"]: r for r in load_runs(rs["dirs"][pid])}
    job = {"base_cache": base_cache, "id": wid, "profile": pid, "mode": mode, "model": rs.get("model"), "status": "running", "done": 0, "total": 0,
           "changed": changed, "records": [], "error": None, "base_dir": str(rs["dirs"][pid]), "started": time.time()}
    with _WLOCK:
        for old in [k for k, v in WHATIF.items() if v["status"] != "running"]:
            shutil.rmtree(STATE / "whatif" / old, ignore_errors=True)
            WHATIF.pop(old, None)
        WHATIF[wid] = job

    def work():
        _TL.profile_path = str(ppath)
        try:
            model = rs.get("model") or ""
            if mode == "local" and model.startswith("ollama:"):
                os.environ["OLLAMA_MODEL"] = model.split(":", 1)[1]  # out/ 의 로컬 기록과 같은 모델로 돌린다
            rp = Replayer(profile_id=pid, mode=mode, events_dir=EVENTS, out_root=root / "runs")
            job["total"] = len(rp.events)
            for ev in rp.events:
                rp.clock.set(ev.at)
                job["records"].append(rp.process(ev))
                job["done"] += 1
            job["status"] = "done"
        except Exception as e:
            job["status"], job["error"] = "error", f"{type(e).__name__}: {e}"
        finally:
            job["elapsed_s"] = round(time.time() - job["started"], 1)
            _TL.profile_path = None
    threading.Thread(target=work, daemon=True, name=f"whatif-{wid}").start()
    return whatif_state(wid)


def whatif_state(wid: str) -> dict:
    job = WHATIF.get(wid)
    if not job:
        raise KeyError("없는 재생")
    base = job.get("base_cache")  # 재생을 시작할 때 읽어 둔 out/ 기록과 비교한다(도중에 out/ 이 다시 쓰여도 흔들리지 않게)
    if base is None:
        base = {r["event_id"]: r for r in load_runs(Path(job["base_dir"]))}
    rows = []
    recs = list(job["records"])
    for r in recs:
        if r["event_id"] not in base:  # 비교할 원래 기록이 없는 사건은 세지 않는다
            continue
        b = base[r["event_id"]]
        fa, fb = b.get("final") or {}, r.get("final") or {}
        if fa.get("decision") != fb.get("decision"):
            rows.append({"event_id": r["event_id"], "event": rec_view(r, {})["event"],
                         "before": {k: b.get(k) for k in ("final", "rule", "rules_applied")},
                         "after": {k: r.get(k) for k in ("final", "rule", "rules_applied")}})
    keep = ("id", "profile", "mode", "model", "status", "done", "total", "changed", "error")
    return jsonable({**{k: job[k] for k in keep}, "elapsed_s": job.get("elapsed_s") or round(time.time() - job["started"], 1),
                     "rows": rows, "base_n": len(base),
                     "judge_models": sorted({str(r.get("model")) for r in recs if r.get("stage") == "judge"}),
                     "llm_events": sum(1 for r in recs if r.get("stage") == "judge"),
                     "llm_errors": sum(1 for r in recs if isinstance(r.get("llm"), dict) and r["llm"].get("error"))})


def live_token() -> str:
    tok = os.getenv("KEYJIGI_API_TOKEN", "").strip()
    if tok:
        return tok
    f = LIVE_STATE / "api_token"
    return f.read_text(encoding="utf-8").strip() if f.is_file() else ""


def live_conn(timeout: float) -> http.client.HTTPConnection:
    return http.client.HTTPConnection(LIVE_URL.hostname or "127.0.0.1", LIVE_URL.port or 7441, timeout=timeout)


def stream_ticket(auth: str) -> str:
    """감시 API 의 POST /v1/stream/ticket 으로 SSE 1회용 표를 받는다(JSON 쓰기 규칙에 맞춰 Content-Type 을 붙인다)."""
    c = live_conn(10)
    try:
        c.request("POST", "/v1/stream/ticket", body=b"{}",
                  headers={"Authorization": auth, "Content-Type": "application/json", "Accept": "application/json"})
        r = c.getresponse()
        data = r.read()
    finally:
        c.close()
    if r.status != 200:
        raise PermissionError(f"표 발급 거부({r.status})")
    t = (json.loads(data or b"{}") or {}).get("ticket") or ""
    if not t:
        raise PermissionError("표 없음")
    return t


# ---------- HTTP ----------

# 요청 출처 검사. 감시 서버 토큰을 붙여 중계하므로 이 주소로 오는 요청은 이 화면이 보낸 요청만 받는다
ALLOWED_HOSTS = {"127.0.0.1", "localhost"}
CSRF_COOKIE = "kj_csrf"
CSRF_HEADER = "X-Keyjigi-CSRF"
_csrf_issued: dict[str, float] = {}  # 페이지를 열 때마다 새로 발급한 세션 토큰
_csrf_lock = threading.Lock()


def issue_csrf() -> str:
    t = secrets.token_urlsafe(32)
    with _csrf_lock:
        _csrf_issued[t] = time.time()
        while len(_csrf_issued) > 500:
            _csrf_issued.pop(next(iter(_csrf_issued)))
    return t


def csrf_known(t: str) -> bool:
    with _csrf_lock:
        return any(secrets.compare_digest(t, k) for k in _csrf_issued)


MAX_BODY = 256 * 1024  # 화면 서버 쓰기 요청 본문 상한


class BadRequest(Exception):
    def __init__(self, code: int, msg: str):
        super().__init__(msg)
        self.code = code


def safe_profile(pid) -> str:
    """프로필 이름은 실제 프로필 목록 안의 값만 받는다(../ 로 프로필 폴더 밖을 읽고 쓰는 공격 차단)."""
    if pid is None or pid == "":
        return profile_ids()[0]
    if not isinstance(pid, str) or pid not in profile_ids():
        raise BadRequest(400, "없는 프로필")
    return pid


class Handler(BaseHTTPRequestHandler):
    server_version = "kijigi/1"
    timeout = 10  # 소켓 읽기 시한. 머리글이나 본문을 끝내지 않는 느린 연결을 10초 뒤 끊는다

    def forbid(self, write: bool) -> str | None:
        """막을 이유를 돌려준다. 없으면 None."""
        port = self.server.server_address[1]
        host = (self.headers.get("Host") or "").strip().lower()
        hname, _, hport = host.rpartition(":") if ":" in host else (host, "", "")
        if hname not in ALLOWED_HOSTS or (hport and hport != str(port)):
            return "허용하지 않은 Host"
        origins = {f"http://{h}:{port}" for h in ALLOWED_HOSTS}
        origin = self.headers.get("Origin")
        if origin is not None and origin not in origins:
            return "허용하지 않은 Origin"
        if self.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site"):
            return "다른 사이트에서 온 요청"
        if not write:
            return None
        if origin is None:
            return "Origin 이 없는 쓰기 요청"
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            return "쓰기 요청은 application/json 만 받는다"
        cookies = {}
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k:
                cookies[k] = v
        c = cookies.get(CSRF_COOKIE, "")
        h = self.headers.get(CSRF_HEADER, "")
        if not c or not h or not secrets.compare_digest(c, h) or not csrf_known(c):
            return "세션 토큰이 맞지 않는다"
        return None

    def deny(self, why: str):
        self.send_json({"error": why}, 403)

    def log_message(self, fmt, *args):
        if os.getenv("APP_LOG"):
            super().log_message(fmt, *args)

    def send_json(self, obj, code: int = 200):
        body = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def content_length(self) -> int:
        raw = (self.headers.get("Content-Length") or "0").strip()
        if not raw.isdigit():
            raise BadRequest(400, "Content-Length 가 0 이상 정수가 아니다")
        n = int(raw)
        if n > MAX_BODY:
            raise BadRequest(413, "본문이 너무 크다")
        return n

    def body(self) -> dict:
        n = self.content_length()
        try:
            d = json.loads(self.rfile.read(n) or b"{}") if n else {}
        except (ValueError, UnicodeDecodeError):
            raise BadRequest(400, "JSON 아님") from None
        if not isinstance(d, dict):
            raise BadRequest(400, "JSON 객체가 아니다")
        return d

    def guard(self, fn):
        try:
            fn()
        except BadRequest as e:
            self.close_connection = True
            self.send_json({"error": str(e)}, e.code)
        except Exception as e:
            self.send_json({"error": f"{type(e).__name__}: {e}"}, 500)


    def live(self, method: str):
        """/api/live/<경로> 를 /v1/<경로> 로 넘긴다. 허용한 경로만, Authorization 은 서버에서 붙인다."""
        u = urlparse(self.path)
        sub = u.path[len("/api/live"):]
        allow = LIVE_GET if method == "GET" else LIVE_POST
        if not allow.match(sub):
            return self.send_json({"error": "없는 주소"}, 404)
        tok = live_token()
        if not tok:
            return self.send_json({"error": "live_offline", "detail": "감시 서버 토큰이 없다(make watch)"}, 503)
        target = "/v1" + sub + (f"?{u.query}" if u.query else "")
        headers = {"Authorization": f"Bearer {tok}", "Accept": "application/json"}
        body = None
        if method == "POST":
            try:
                n = self.content_length()
            except BadRequest as e:
                self.close_connection = True
                return self.send_json({"error": str(e)}, e.code)
            body = self.rfile.read(n) if n else b"{}"
            headers["Content-Type"] = "application/json"
            if self.headers.get("Idempotency-Key"):
                headers["Idempotency-Key"] = self.headers["Idempotency-Key"]
        if sub == "/stream":
            return self.live_stream(target, headers)
        try:
            c = live_conn(120)
            c.request(method, target, body=body, headers=headers)
            r = c.getresponse()
            data = r.read()
            c.close()
        except OSError:
            return self.send_json({"error": "live_offline", "detail": "감시 서버(127.0.0.1:7441)에 닿지 않는다"}, 503)
        self.send_response(r.status)
        self.send_header("Content-Type", r.getheader("Content-Type") or "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def live_stream(self, target: str, headers: dict):
        """SSE 는 60초 1회용 표로 연다. 긴 수명 토큰은 표를 받는 POST 의 Authorization 머리글에만 싣는다."""
        try:
            ticket = stream_ticket(headers["Authorization"])
        except OSError:
            return self.send_json({"error": "live_offline"}, 503)
        except PermissionError as e:
            return self.send_json({"error": "ticket_denied", "detail": str(e)}, 502)
        sse = {"Accept": "text/event-stream"}
        if self.headers.get("Last-Event-ID"):
            sse["Last-Event-ID"] = self.headers["Last-Event-ID"]
        path, _, query = target.partition("?")
        keep = [(k, v) for k, vs in parse_qs(query).items() if k not in ("token", "ticket") for v in vs]
        target = path + "?" + urlencode(keep + [("ticket", ticket)], quote_via=quote)
        try:
            c = live_conn(60)
            c.request("GET", target, headers=sse)
            r = c.getresponse()
        except OSError:
            return self.send_json({"error": "live_offline"}, 503)
        if r.status != 200:
            data = r.read()
            c.close()
            self.send_response(r.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        try:
            while True:
                line = r.readline()
                if not line:
                    break
                self.wfile.write(line)
                if line in (b"\n", b"\r\n"):
                    self.wfile.flush()
        except (OSError, http.client.HTTPException):
            pass
        finally:
            c.close()
        self.close_connection = True

    def do_GET(self):
        u = urlparse(self.path)
        path = u.path
        why = self.forbid(write=False)
        if why:
            return self.deny(why)
        if path.startswith("/api/live/"):
            return self.live("GET")
        mode = (parse_qs(u.query).get("mode") or [None])[0]
        routes = {"/api/meta": api_meta, "/api/compare": lambda: api_compare(mode), "/api/score": lambda: api_score(mode),
                  "/api/artifacts": lambda: api_artifacts(mode), "/api/learning": lambda: api_learning(mode),
                  "/api/session": lambda: SESSION.state() if SESSION else None}
        if path.startswith("/api/whatif/"):
            return self.guard(lambda: self.send_json(whatif_state(path.rsplit("/", 1)[1])))
        if path in routes:
            return self.guard(lambda: self.send_json(routes[path]()))
        self.static(path)

    def do_POST(self):
        path = urlparse(self.path).path
        why = self.forbid(write=True)
        if why:
            return self.deny(why)
        if path.startswith("/api/live/"):
            return self.live("POST")
        if path == "/api/session":
            return self.guard(lambda: self.send_json(new_session(safe_profile(self.body().get("profile"))).state()))
        if path == "/api/whatif":
            return self.guard(lambda: self.send_json(whatif_start(self.body())))
        if not SESSION:
            return self.send_json({"error": "세션이 없다"}, 409)
        if path == "/api/session/step":
            def run():
                SESSION.step()
                self.send_json(SESSION.state())
            return self.guard(run)
        if path == "/api/session/decide":
            def run():
                err = SESSION.decide(self.body())
                self.send_json({"error": err} if err else SESSION.state(), 409 if err else 200)
            return self.guard(run)
        self.send_json({"error": "없는 주소"}, 404)

    def do_PUT(self):
        self.send_json({"error": "없는 주소"}, 405)

    do_DELETE = do_PATCH = do_PUT

    def static(self, path: str):
        f = (DIST / path.lstrip("/")).resolve()
        if not str(f).startswith(str(DIST.resolve())) or not f.is_file():
            f = DIST / "index.html"
        if not f.exists():
            body = "app/web/dist 가 없다. make -C app web 으로 먼저 빌드한다.".encode()
            self.send_response(503)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)
            return
        data = f.read_bytes()
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if f.suffix == ".woff2":
            ctype = "font/woff2"
        self.send_response(200)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text/") or f.suffix == ".js" else ""))
        self.send_header("Cache-Control", "no-cache" if f.name == "index.html" else "public, max-age=3600")
        if f.name == "index.html":
            # 화면이 읽어 X-Keyjigi-CSRF 헤더로 다시 보내야 하므로 HttpOnly 는 붙이지 않는다
            self.send_header("Set-Cookie", f"{CSRF_COOKIE}={issue_csrf()}; Path=/; SameSite=Strict")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main():
    STATE.mkdir(exist_ok=True)
    # 포트는 1개로 고정한다(기본 7440, APP_PORT 로만 바꾼다). 쓰는 중이면 다른 번호로 옮기지 않고 멈춘다
    port = PORT
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError:
        sys.exit(f"{port} 번 포트를 다른 프로세스가 쓰고 있다. `lsof -nP -iTCP:{port} -sTCP:LISTEN` 으로 찾아 끈 뒤 다시 띄운다.")
    print(f"키지기: http://127.0.0.1:{port}  (mode={MODE}, domain={os.getenv('DOMAIN') or 'generic'})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
