"""agent-core 명령줄: replay, compare, verify, report, rehash."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from .domain_loader import ROOT

EVENTS = ROOT / "events"
SCENARIOS = ROOT / "domain" / "apikey_guard" / "scenarios"
OUT = Path(os.getenv("AGENT_CORE_OUT") or ROOT / "out")  # 모델 비교와 반복 실행은 out/bench 같은 다른 폴더로


def main() -> None:
    load_dotenv(ROOT / ".env")
    p = argparse.ArgumentParser(prog="agent-core")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("replay", help="이벤트를 가상 시계로 재생")
    r.add_argument("--profile", default="A")
    r.add_argument("--mode", choices=["offline", "local", "neon", "claude", "live"], default="offline")
    r.add_argument("--interactive", action="store_true", help="승인을 터미널에서 묻는다")
    c = sub.add_parser("compare", help="프로필 A와 B 판정 비교")
    c.add_argument("--mode", choices=["offline", "local", "neon", "claude", "live"], default="offline")
    v = sub.add_parser("verify", help="expect 와 실제 판정 비교")
    v.add_argument("--strict", action="store_true", help="하나라도 틀리면 종료 코드 1")
    sub.add_parser("report", help="runs.jsonl 을 report.html 로")
    ln = sub.add_parser("learn", help="원칙 학습 시나리오: 같은 사건과 같은 사용자 응답을 학습 끔과 켬으로 재생해 비교")
    ln.add_argument("--mode", choices=["offline", "local", "neon", "claude"], default="offline")
    ln.add_argument("--profile", default="A")
    sub.add_parser("rehash", help="이벤트 content_sha256 다시 계산")
    h = sub.add_parser("holdout", help="처음 보는 사건 40건 평가(판단 방식 x 모델 x 프로필)")
    h.add_argument("--mode", choices=["offline", "local", "claude"], default="offline")
    h.add_argument("--profile", default="A")
    h.add_argument("--judge", choices=["rule", "llm", "combined"], default="combined")
    h.add_argument("--tag", default="", help="실행 이름 접미사(예: -r2)")
    w = sub.add_parser("watch", help="실시간 감시 데몬: 커넥터 폴링 → 같은 파이프라인, 승인 대기는 재시작 뒤에도 남는다")
    w.add_argument("--once", action="store_true", help="모든 커넥터를 1번 폴링하고 대기열을 처리한 뒤 끝낸다")
    w.add_argument("--only", default="", help="쉼표로 고른 커넥터만(예: git_commits,deprecations)")
    w.add_argument("--serve", action="store_true", help="API 서버(127.0.0.1)를 함께 띄운다")
    w.add_argument("--port", type=int, default=int(os.getenv("KEYJIGI_API_PORT", "7441")))
    w.add_argument("--tick", type=float, default=5.0, help="감시 루프 간격(초)")
    w.add_argument("--config", default=None, help="설정 파일(기본 domain/apikey_guard/live.yaml)")
    tr = sub.add_parser("trace-records", help="핵심 실행 기록 7건을 LangSmith 추적과 함께 재생하고 공개 공유 링크를 만든다")
    tr.add_argument("--mode", choices=["offline", "local", "claude"], default="claude")
    tr.add_argument("--profile", default="A")
    tr.add_argument("--publish-only", action="store_true", help="재생 없이 기존 실행 폴더의 trace 만 검증하고 공유")
    a = p.parse_args()
    global EVENTS
    from .domain_loader import load_domain
    EVENTS = getattr(load_domain(), "EVENTS_DIR", None) or EVENTS  # 도메인 폴더의 events/ 우선

    if a.cmd == "replay":
        from .pipeline import Replayer
        rp = Replayer(profile_id=a.profile, mode=a.mode, events_dir=EVENTS, out_root=OUT, interactive=a.interactive)
        print(f"# replay {rp.run_id} model={rp.model_name} domain={rp.adapter.NAME} events={len(rp.events)}")
        rp.run()
        print(f"# 기록: {rp.out / 'runs.jsonl'}")
    elif a.cmd == "compare":
        from .verify import compare, print_compare
        print_compare(compare(OUT / f"{a.mode}-A", OUT / f"{a.mode}-B"), f"{a.mode}-A", f"{a.mode}-B")
    elif a.cmd == "verify":
        from .verify import print_score, score
        runs = sorted(d for d in OUT.glob("*") if (d / "runs.jsonl").exists()) if OUT.exists() else []
        if not runs:
            print("재생 기록이 없다. 먼저 make demo-offline 을 돌린다.")
            sys.exit(1)
        bad = False
        import json as _json
        allsc = {}
        for d in runs:
            s = score(d, EVENTS)
            print_score(s)
            allsc[d.name] = {k: v for k, v in s.items() if k != "rows"}
            bad |= s["accuracy"] < 1.0
        lp = OUT / "learning"
        if lp.exists():  # 원칙 학습 시나리오(학습 전과 후)
            from .verify import learning_compare, print_learning
            learn = {}
            for d in sorted(x for x in lp.glob("*") if (x / "runs.jsonl").exists()):
                s = score(d, EVENTS)
                print_score(s)
                learn[d.name] = {k: v for k, v in s.items() if k != "rows"}
            for b in sorted(lp.glob("*-before")):
                a_dir = lp / b.name.replace("-before", "-after")
                if (b / "runs.jsonl").exists() and (a_dir / "runs.jsonl").exists():
                    c = learning_compare(b, a_dir, SCENARIOS / "learning" / "events")
                    print_learning(c, b.name.replace("-before", ""))
                    learn[b.name.replace("-before", "") + "-compare"] = c
            allsc["learning"] = learn
        (OUT / "scores.json").write_text(_json.dumps(allsc, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"# 지표 저장: {OUT / 'scores.json'}")
        if a.strict and bad:
            sys.exit(1)
    elif a.cmd == "learn":
        learn_main(a.mode, a.profile)
    elif a.cmd == "report":
        from .report import build_report
        print(f"# 보고서: {build_report(OUT, EVENTS)}")
    elif a.cmd == "watch":
        from .live.cli import watch_main
        watch_main(a)
    elif a.cmd == "holdout":
        from .holdout import run as holdout_run
        holdout_run(a.mode, a.profile, a.judge, OUT / "holdout", a.tag)
    elif a.cmd == "trace-records":
        from . import tracing
        if not (tracing.load_env_file() and tracing.enabled()):
            print("# LangSmith 키 파일이 없거나 LANGSMITH_TRACING 이 true 가 아니라 건너뛴다(KEYJIGI_LANGSMITH_ENV)")
            return
        run_dir = OUT / f"{a.mode}-{a.profile}-trace"
        if not a.publish_only:
            from .pipeline import Replayer
            os.environ["EVENTS_ONLY"] = ",".join(e for e, _, _ in tracing.RECORDS)
            rp = Replayer(profile_id=a.profile, mode=a.mode, events_dir=EVENTS, out_root=OUT, run_name=run_dir.name)
            print(f"# trace-records {rp.run_id} model={rp.model_name} project={os.environ.get('LANGSMITH_PROJECT')} events={len(rp.events)}")
            rp.run()
        tracing.publish(run_dir)
        print(f"# 공유 링크: {run_dir / 'shared_links.json'}")
    elif a.cmd == "rehash":
        from .events import rehash
        print("# 다시 계산:", rehash(EVENTS) or "바뀐 것 없음")


def learn_main(mode: str, profile: str) -> None:
    """원칙 학습 시나리오를 2번 재생한다: 학습 끔(KEYJIGI_LEARN=0)과 학습 켬. 사건과 사용자 응답은 같다."""
    import json
    from .pipeline import Replayer
    from .verify import learning_compare, print_learning
    ev_dir = SCENARIOS / "learning" / "events"
    out = OUT / "learning"
    out.mkdir(parents=True, exist_ok=True)
    prev = os.environ.get("KEYJIGI_LEARN")
    try:
        for tag, flag in (("before", "0"), ("after", "1")):
            os.environ["KEYJIGI_LEARN"] = flag
            rp = Replayer(profile_id=profile, mode=mode, events_dir=ev_dir, out_root=out, scenario=True,
                          run_name=f"{mode}-{profile}-{tag}")
            print(f"# learn {rp.run_id} model={rp.model_name} 학습={'켬' if flag == '1' else '끔'} events={len(rp.events)}")
            rp.run()
    finally:
        if prev is None:
            os.environ.pop("KEYJIGI_LEARN", None)
        else:
            os.environ["KEYJIGI_LEARN"] = prev
    c = learning_compare(out / f"{mode}-{profile}-before", out / f"{mode}-{profile}-after", ev_dir)
    print_learning(c, f"{mode}-{profile}")
    (out / f"{mode}-{profile}-summary.json").write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"# 비교 저장: {out / f'{mode}-{profile}-summary.json'}")
