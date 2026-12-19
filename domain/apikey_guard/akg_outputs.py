"""결과물 3종: 키 교체 절차서(긴급 폐기 10단계, 계획 교체 9단계), 모델 교체 PR 초안(영향 파일과 diff), 비용 원인 보고."""
from __future__ import annotations

import difflib
import json
import re
from datetime import datetime
from pathlib import Path

import akg_engine as E
from akg_labels import BUDGET_ALERT, LIVE, MATCH_KIND, PLATFORM, PROVIDER, REASON, humanize, ko

REPOS = Path(__file__).parent / "data" / "repos"
REPO_PATHS: dict[str, Path] = {}  # 실시간 감시: 저장소 이름 → 실제 경로(live.yaml scan_repos)


def repo_root(repo: str) -> Path:
    return REPO_PATHS.get(repo) or REPOS / repo

PROVIDER_STEPS = {
    "openai": {
        "new": "platform.openai.com의 프로젝트 API keys에서 새 프로젝트 키를 만들고, 만료일과 프로젝트 월 예산 강제 차단(hard enforcement)을 켠다",
        "revoke": "같은 화면에서 옛 키를 Revoke 한다",
        "check": "옛 키로 GET /v1/me 를 불러 401이 오는지 본다",
        "audit": "Usage API(관리자 키)로 api_key_id 기준 1시간 단위 토큰 수를 내려받는다",
        "billing": "help.openai.com 결제 문의로 무단 사용 구간과 증빙을 보낸다",
        "src": "출처: OpenAI, Best practices for API key safety",
    },
    "anthropic": {
        "new": "console.anthropic.com의 API Keys에서 새 키를 만들고 워크스페이스 지출 한도를 건다",
        "revoke": "옛 키를 비활성화한 뒤 지운다(자동 비활성화 메일을 받았으면 다시 켜지 않는다)",
        "check": "옛 키로 GET /v1/models 를 불러 401이 오는지 본다",
        "audit": "Usage and Cost API로 1시간 단위 사용량을 내려받는다",
        "billing": "콘솔 지원 요청으로 무단 사용 구간과 증빙을 보낸다",
        "src": "출처: Anthropic, API key best practices",
    },
    "google": {
        "new": "Google AI Studio 또는 Cloud 콘솔 사용자 인증 정보에서 새 키를 만들고 API 제한(Generative Language API만)과 출처 제한, 프로젝트 지출 상한을 건다",
        "revoke": "옛 키를 먼저 비활성화하고, 새 키 동작을 확인한 뒤 지운다",
        "check": "옛 키로 models 목록을 불러 거절되는지 본다(삭제는 반영까지 시간이 걸려 폐기 요청 수락과 폐기 완료를 나눠 확인한다)",
        "audit": "Cloud Monitoring의 키별(per-credential) 지표와 결제 보고서로 노출 이후 1시간 단위 비용을 본다",
        "billing": "Cloud Billing 지원에 청구 조정을 요청한다(이상 탐지 보고, 키별 지표, 내 서버 트래픽 캡처 첨부)",
        "src": "출처: Google, Gemini API key 문서와 API keys best practices",
    },
}

LOCATION_STEPS = {
    "railway": "Railway 프로젝트 Variables에서 값을 새 키로 바꾸고 재배포한다",
    "vercel": "Vercel 프로젝트 Settings, Environment Variables에서 값을 바꾸고 재배포한다",
    "github_actions": "GitHub 저장소 Settings, Secrets and variables, Actions에서 값을 바꾼다",
    "local": "로컬 .env 파일의 값을 바꾸고 커밋 대상에서 빠졌는지(.gitignore) 확인한다",
}


def _usage_rows(ledger, key_id: str, now) -> list[dict]:
    return sorted([p for p in E.payloads(ledger, "usage_snapshot", now) if p["key_id"] == key_id],
                  key=lambda p: p["window_start"])


def runbook(kind: str, ev, key_id: str, ctx: dict) -> tuple[str, str]:
    inv_keys, _ = E.inventory(ctx["ledger"], ev.at)
    k = inv_keys.get(key_id, {})
    prov = k.get("provider", "google")
    st = PROVIDER_STEPS[prov]
    locs = (ctx["profile"].data.get("key_locations") or {}).get(key_id, [])
    loc_lines = [f"   - {LOCATION_STEPS.get(l, l)}" for l in locs] or ["   - 저장 위치 기록 없음, 장부의 위치 기록부터 채운다"]
    head = [f"# 키 교체 절차서: {key_id}", "",
            f"- 발생: {ev.at:%Y-%m-%d %H:%M}",
            f"- 제공사: {PROVIDER[prov]}, 프로젝트 {k.get('project')}, 끝 4자리 {k.get('last4')}, 지문 {k.get('fingerprint_sha256', '')[:12]}",
            f"- 저장 위치: {', '.join(ko(PLATFORM, l) for l in locs) or '-'}",
            f"- 판단: {ko(REASON, ctx['final']['reason_code'])}, {ctx['rule']['explain']}",
            f"- 에이전트 요약: {humanize(ctx['final'].get('draft') or '') or '-'}", ""]
    if kind == "runbook_emergency":
        title = f"긴급 폐기 10단계({key_id})"
        steps = [
            f"키 식별: 지문 {k.get('fingerprint_sha256', '')[:12]}, 끝 4자리 {k.get('last4')}, 처음 본 위치와 시각을 적는다. 원문은 적지 않는다.",
            f"살아 있는지 확인: 제공사 읽기 호출로 유효, 폐기 요청 수락, 폐기 완료를 가른다. 지금 상태: {ko(LIVE, ctx.get('live_status', 'valid'))}.",
            "즉시 폐기 승인 요청: 승인 화면에서 승인하면 옛 키를 폐기한다. 이중 키 기간은 두지 않는다.",
            f"폐기 완료 확인: {st['check']}.",
            f"새 키 발급: {st['new']}.",
            "사용처 교체:\n" + "\n".join(loc_lines),
            f"사용 기록 감사: {st['audit']}. 처음 보는 모델이 있으면 탈취 신호로 적는다.",
            "지출 상한 확인: 월 상한의 강제 차단이 켜져 있는지 본다.",
            "코드 기록 정리: 기록 지우기는 폐기를 끝낸 뒤에만 한다.",
            f"장부 닫기: 사건 상태를 폐기 완료로 바꾸고 청구 조정을 요청한다. {st['billing']}.",
        ]
    else:
        title = f"계획 교체 9단계({key_id})"
        steps = [
            "키 식별과 사용처 목록 작성:\n" + "\n".join(loc_lines),
            f"새 키 발급: {st['new']}.",
            "새 키를 대기 상태로 사용처에 넣는다.",
            "대표 사용처 1곳에서 새 키로 실제 호출이 되는지 확인한다.",
            "나머지 사용처를 바꾼다.",
            "옛 키 사용이 0건인지 하루 동안 본다.",
            f"옛 키 폐기 승인 요청 뒤 폐기한다: {st['revoke']}.",
            f"옛 키 거절과 새 키 성공을 함께 확인한다: {st['check']}.",
            "장부에 교체일과 다음 교체 예정일(90일 뒤)을 적는다.",
        ]
    body = head + [f"## {title}", ""] + [f"{i}. {s}" for i, s in enumerate(steps, 1)] + [
        "", "## 확인 항목", "", "- 재배포 뒤 오류율이 평소 수준인지", "- 옛 키로 들어온 요청이 0건인지", "",
        st["src"] + ", GitHub Docs, Remediating a leaked secret"]
    return title, "\n".join(body) + "\n"


def cost_report(ev, key_id: str, ctx: dict) -> tuple[str, str]:
    ledger, now = ctx["ledger"], ev.at
    rows = _usage_rows(ledger, key_id, now)
    cur = ev.payload if ev.source == "usage_snapshot" else (rows[-1] if rows else None)
    if ev.source == "usage_snapshot" and all(r["window_start"] != cur["window_start"] for r in rows):
        rows.append(cur)
    inv_keys, _ = E.inventory(ledger, now)
    usual = max(1, inv_keys.get(key_id, {}).get("usual_hour_krw", 1))
    jobs = [j for j in E.jobs(ledger, now) if j.get("key_id") == key_id]
    m = ctx["rule"]["metrics"]
    lines = [f"# 비용 원인 보고: {key_id}", "",
             f"- 발생: {now:%Y-%m-%d %H:%M}, 판단: {ko(REASON, ctx['final']['reason_code'])}",
             f"- 결론: {ctx['rule']['explain']}",
             f"- 평소 1시간 비용: {usual:,}원(키 목록 기준)",
             f"- 예산 경보: {', '.join(ko(BUDGET_ALERT, a) for a in m.get('budget_alerts', [])) or '-'}", "",
             "## 시간대별 비용", "", "| 구간 | 1시간 비용 | 평소 대비 | 요청 수 | 내 서버 요청 | 예정 작업 |", "|---|---|---|---|---|---|"]
    for r in rows:
        ws, we = datetime.fromisoformat(r["window_start"]), datetime.fromisoformat(r["window_end"])
        job = next((j["title"] for j in jobs if datetime.fromisoformat(j["start"]) < we and datetime.fromisoformat(j["end"]) > ws), "-")
        lines.append(f"| {r['window_start'][5:16].replace('T', ' ')}~{r['window_end'][11:16]} | {r['hour_cost_krw']:,}원 | "
                     f"{r['hour_cost_krw'] / usual:.1f}배 | {r['requests']:,}건 | {r['server_requests']:,}건 | {job} |")
    if cur:
        top = max(cur["models"].items(), key=lambda kv: kv[1])
        lines += ["", "## 근거 3개", "",
                  f"1. 1시간 비용 {cur['hour_cost_krw']:,}원, 평소 {usual:,}원의 {cur['hour_cost_krw'] / usual:.1f}배다.",
                  f"2. 비용의 대부분은 {top[0]}({top[1]:,}원)에서 나왔다.",
                  f"3. 같은 구간 내 서버 요청은 {cur['server_requests']:,}건이고, 예정 작업 대조 결과는 {m.get('job', '일치 없음')}이다."]
    lines += ["", "## 청구 조정 요청에 붙일 증빙", "", "- 이 보고서의 시간대별 표", "- 제공사 키별 사용량 내보내기(노출 이후 구간)",
              "- 내 서버 요청 기록(같은 구간)", "- 폐기와 한도 변경 실행 기록(에이전트 실행 기록 파일)"]
    return f"비용 원인 보고({key_id})", "\n".join(lines) + "\n"


def pr_draft(ev, ctx: dict) -> tuple[str, str, str]:
    p = ev.payload
    repo, model, new = p["repo"], p["model"], p.get("replacement") or "새 모델"
    code = [m for m in p["matches"] if m["kind"] == "code"]
    other = [m for m in p["matches"] if m["kind"] != "code"]
    names = [model] + ([re.sub(r"-\d{8}$", "", model)] if re.search(r"-\d{8}$", model) else [])  # 날짜 꼬리표 없는 별칭
    pat = re.compile(r"([\"'])(?:" + "|".join(re.escape(n) for n in names) + r")\1")
    diffs = []
    for path in sorted({m["path"] for m in code}):
        f = repo_root(repo) / path
        if f.exists():
            old = f.read_text(encoding="utf-8").splitlines(keepends=True)
            lines_to_fix = {m["line"] for m in code if m["path"] == path}
        else:  # 저장소 사본이 없으면 공지가 알려 준 호출 줄만으로 diff 를 만든다
            old = [m["text"] + "\n" for m in code if m["path"] == path]
            lines_to_fix = set(range(1, len(old) + 1))
        newl = [pat.sub(lambda mm: f"{mm.group(1)}{new}{mm.group(1)}", l) if i in lines_to_fix else l
                for i, l in enumerate(old, 1)]
        diffs.append("".join(difflib.unified_diff(old, newl, f"a/{path}", f"b/{path}")))
    retired = ctx["final"]["reason_code"] == "model_retired"
    title = f"{model} {'종료(' + p['retire_at'] + ') 뒤 404 대응' if retired else '종료(' + p['retire_at'] + ') 대응'}, {new}로 교체"
    demo = ctx["rule"]["metrics"].get("demo_at", "")
    body = [f"# {title}", "",
            f"- 공지일: {p['announced_at']}, 출처 {p['url']}",
            f"- 저장소: {repo}" + (f", 다음 시연 {demo[:10]}" if demo else ""),
            f"- 에이전트 요약: {humanize(ctx['final'].get('draft') or '') or '-'}", "",
            "## 바꾸는 호출 위치", ""] + [f"- {m['path']} {m['line']}번째 줄: `{m['text']}`" for m in code] + [
            "", "## 제외한 언급(주석과 문서)", ""] + ([f"- {m['path']} {m['line']}번째 줄 ({ko(MATCH_KIND, m['kind'])})" for m in other] or ["- 없음"]) + [
            "", "## 오류 로그", ""] + ([f"- {e}" for e in p.get("error_log", [])] or ["- 없음"]) + [
            "", "## 시연 전 시험", "", f"- [ ] {new}로 바꾼 뒤 주요 기능 1번씩 호출", "- [ ] 응답 형식과 길이 비교",
            "- [ ] 단가 차이 확인(연동 시 가격표 기준)", "", "## 변경(diff)", "", "```diff", "".join(diffs).rstrip(), "```"]
    return title, "\n".join(body) + "\n", "".join(diffs)


def make(final: dict, ev, ctx: dict) -> list[dict]:
    """판정에 맞는 결과물을 out/<run>/deliverables/ 에 쓴다."""
    rule = ctx["rule"]
    d = ctx["out_dir"] / "deliverables"
    d.mkdir(exist_ok=True)
    key = rule["metrics"].get("key_id") or ev.payload.get("key_id")
    out = []
    for kind in rule.get("outputs", []):
        if kind.startswith("runbook") and key:
            title, text = runbook(kind, ev, key, ctx)
            path = d / f"{ev.id}_runbook_{key}.md"
            path.write_text(text, encoding="utf-8")
            out.append({"kind": "runbook", "variant": kind.split("_")[1], "title": title, "path": str(path.relative_to(ctx["out_dir"]))})
        elif kind == "cost_report" and key:
            title, text = cost_report(ev, key, ctx)
            path = d / f"{ev.id}_cost_{key}.md"
            path.write_text(text, encoding="utf-8")
            out.append({"kind": "cost_report", "title": title, "path": str(path.relative_to(ctx["out_dir"]))})
        elif kind == "pr_draft":
            title, text, diff = pr_draft(ev, ctx)
            path = d / f"{ev.id}_pr_{ev.payload['repo']}.md"
            path.write_text(text, encoding="utf-8")
            path.with_suffix(".diff").write_text(diff, encoding="utf-8")
            out.append({"kind": "pr_draft", "title": title, "path": str(path.relative_to(ctx["out_dir"])),
                        "diff_path": str(path.with_suffix(".diff").relative_to(ctx["out_dir"]))})
    return out
