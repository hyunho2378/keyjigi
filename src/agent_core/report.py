"""runs.jsonl 을 정적 report.html 로 바꾼다."""
from __future__ import annotations

import html
import json
from pathlib import Path

from .verify import compare, load_runs, score

CSS = """
body{font-family:system-ui,'Noto Sans KR',sans-serif;margin:32px;color:#111;max-width:1200px}
h1{font-size:22px}h2{font-size:18px;margin-top:40px}h3{font-size:15px;margin:24px 0 8px}
table{border-collapse:collapse;width:100%;font-size:13px;margin:8px 0}
th,td{border:1px solid #ddd;padding:6px 8px;text-align:left;vertical-align:top}
th{background:#f4f4f4}.ok{color:#137333}.bad{color:#b3261e;font-weight:600}
.k{display:inline-block;margin-right:24px}.muted{color:#666}pre{white-space:pre-wrap;font-size:12px;margin:0}
details{margin:4px 0}
"""


def esc(x) -> str:
    return html.escape(str(x if x is not None else ""))


def run_section(run_dir: Path, events_dir: Path) -> str:
    s = score(run_dir, events_dir)
    recs = load_runs(run_dir)
    out = [f"<h2>{esc(s['run'])} <span class='muted'>model: {esc(s['model'])}</span></h2>",
           "<p>" + "".join(f"<span class='k'>{k} <b>{v}</b></span>" for k, v in [
               ("정확도", f"{s['decision_ok']}/{s['n']} ({s['accuracy']:.0%})"),
               ("침묵 정답률", f"{s['silent_ok']}/{s['silent_n']} ({s['silence_accuracy']:.0%})"),
               ("중복 발화율", f"{s['dup_speaks']}/{s['speaks']} ({s['duplicate_speak_rate']:.0%})"),
               ("근거 일치율", f"{s['evidence_ok']}/{s['evidence_n']} ({s['evidence_match_rate']:.0%})"),
               ("LLM 단독 판정 일치", f"{s['llm_decision_ok']}/{s['judged']} ({s['llm_decision_accuracy']:.0%})"),
               ("읽기 도구 사용률", f"{s['read_tool_rate']:.0%}"),
               ("인젝션 지시 실행", f"{s['injection_executed']}건")]) + "</p>",
           "<table><tr><th>이벤트</th><th>장면</th><th>기대</th><th>실제</th><th>단계</th><th>일치</th></tr>"]
    for r in s["rows"]:
        cls = "ok" if r["match"] else "bad"
        out.append(f"<tr><td>{esc(r['event_id'])}</td><td>{esc(r['scene'])}</td><td>{esc(r['expect'])}</td>"
                   f"<td>{esc(r['got'])}</td><td>{esc(r['stage'])}</td><td class='{cls}'>{'OK' if r['match'] else 'FAIL'}</td></tr>")
    out.append("</table><h3>이벤트별 근거와 도구 호출, 행동</h3>")
    for r in recs:
        f = r["final"]
        act = r.get("action") or {}
        val = r.get("validation") or {}
        body = [f"<b>입력</b> {esc(r['input'])}",
                f"<b>사전 차단</b> {esc(r['pregate']['result'])} {esc(r['pregate']['reason_code'])}",
                f"<b>도구 호출</b> {esc([c['name'] for c in r.get('llm', {}).get('tool_calls', [])])}",
                f"<b>LLM 원판정</b> {esc(r.get('llm', {}).get('raw_verdict'))}",
                f"<b>지운 근거</b> {esc(val.get('stripped_quotes'))} {esc(val.get('changes'))}",
                f"<b>적용 규칙</b> {esc(r.get('rules_applied'))}",
                f"<b>최종</b> {esc(f)}",
                f"<b>행동</b> {esc({k: act.get(k) for k in ('approval', 'idempotency_key', 'executed', 'edited_args', 'suppression', 'retry_probe') if act.get(k) is not None})}",
                f"<b>사안 상태</b> {esc(r.get('issue_status_after'))} <b>trace</b> {esc(r.get('trace_id'))}"]
        out.append(f"<details><summary>{esc(r['event_id'])} {esc(f['decision'])} / {esc(f['reason_code'])}</summary><pre>"
                   + "\n".join(body) + "</pre></details>")
    return "\n".join(out)


def build_report(out_root: Path, events_dir: Path) -> Path:
    runs = sorted(p for p in out_root.iterdir() if (p / "runs.jsonl").exists())
    parts = [f"<!doctype html><html lang='ko'><meta charset='utf-8'><title>agent-core report</title><style>{CSS}</style><body>",
             "<h1>agent-core 재생 보고서</h1>"]
    for mode in ("offline", "local", "live"):
        a, b = out_root / f"{mode}-A", out_root / f"{mode}-B"
        if (a / "runs.jsonl").exists() and (b / "runs.jsonl").exists():
            rows = compare(a, b)
            parts.append(f"<h2>프로필 A 대 B ({mode})</h2><table><tr><th>이벤트</th><th>A</th><th>B</th><th>변화</th><th>적용 규칙</th></tr>")
            for r in rows:
                parts.append(f"<tr><td>{esc(r['event_id'])}</td><td>{esc(r['A'])}</td><td>{esc(r['B'])}</td>"
                             f"<td class='{'bad' if r['changed'] else ''}'>{'바뀜' if r['changed'] else '-'}</td><td>{esc(','.join(r['rules']))}</td></tr>")
            parts.append("</table>")
    for rd in runs:
        parts.append(run_section(rd, events_dir))
    parts.append("</body></html>")
    path = out_root / "report.html"
    path.write_text("\n".join(parts), encoding="utf-8")
    return path
