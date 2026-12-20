"""결과물 3종: 키 교체 절차서(긴급 폐기 10단계, 계획 교체 9단계), 모델 교체 PR 초안(영향 파일과 diff), 비용 원인 보고."""
from __future__ import annotations

import difflib
import json
import re
from datetime import datetime
from pathlib import Path

import akg_engine as E
import akg_schema as S
import akg_secrets as SEC
from agent_core.security.output_guard import OutputRefused, check_pr_target, write_nofollow
from akg_labels import BUDGET_ALERT, LIVE, MATCH_KIND, PLATFORM, PROVIDER, REASON, humanize, ko

REPOS = Path(__file__).parent / "data" / "repos"
def _and(xs: list[str]) -> str:
    """목록을 쉼표 없이 잇는다: A와 B 그리고 C."""
    xs = [x for x in xs if x]
    if len(xs) <= 1:
        return "".join(xs)
    from akg_labels import josa
    # A와 B, A와 B 그리고 C, A와 B와 C 그리고 D
    return " ".join(josa(x, "과와") for x in xs[:-2]) + (" " if len(xs) > 2 else "") + (
        f"{josa(xs[-2], '과와')} {xs[-1]}" if len(xs) == 2 else f"{xs[-2]} 그리고 {xs[-1]}")


REPO_PATHS: dict[str, Path] = {}  # 실시간 감시: 저장소 이름 → 실제 경로(live.yaml scan_repos)


def repo_root(repo: str) -> Path:
    return REPO_PATHS.get(repo) or REPOS / repo

PROVIDER_STEPS = {
    "openai": {
        "new": "platform.openai.com의 프로젝트 API keys에서 새 프로젝트 키를 만들고 만료일과 프로젝트 월 예산 강제 차단(hard enforcement)을 켠다",
        "revoke": "같은 화면에서 옛 키를 Revoke 한다",
        "check": "옛 키로 GET /v1/me 를 불러 401이 오는지 본다",
        "audit": "Usage API(관리자 키)로 api_key_id 기준 1시간 단위 토큰 수를 내려받는다",
        "billing": "help.openai.com 결제 문의로 무단 사용 구간과 증빙을 보낸다",
        "src": "출처: OpenAI의 Best practices for API key safety",
    },
    "anthropic": {
        "new": "console.anthropic.com의 API Keys에서 새 키를 만들고 워크스페이스 지출 한도를 건다",
        "revoke": "옛 키를 비활성화한 뒤 지운다(자동 비활성화 메일을 받았으면 다시 켜지 않는다)",
        "check": "옛 키로 GET /v1/models 를 불러 401이 오는지 본다",
        "audit": "Usage and Cost API로 1시간 단위 사용량을 내려받는다",
        "billing": "콘솔 지원 요청으로 무단 사용 구간과 증빙을 보낸다",
        "src": "출처: Anthropic의 API key best practices",
    },
    "google": {
        "new": "Google AI Studio 또는 Cloud 콘솔 사용자 인증 정보에서 새 키를 만들고 API 제한(Generative Language API만)과 출처 제한 그리고 프로젝트 지출 상한을 건다",
        "revoke": "옛 키를 먼저 비활성화하고 새 키 동작을 확인한 뒤 지운다",
        "check": "옛 키로 models 목록을 불러 거절되는지 본다(삭제는 반영까지 시간이 걸려 폐기 요청 수락과 폐기 완료를 나눠 확인한다)",
        "audit": "Cloud Monitoring의 키별(per-credential) 지표와 결제 보고서로 노출 이후 1시간 단위 비용을 본다",
        "billing": "Cloud Billing 지원에 청구 조정을 요청한다(이상 탐지 보고와 키별 지표 그리고 내 서버 트래픽 캡처 첨부)",
        "src": "출처: Google의 Gemini API key 문서와 API keys best practices",
    },
}

# 절차를 따로 적지 않은 제공사(처음 보는 제공사 포함)의 공통 절차
GENERIC_STEPS = {
    "new": "제공사 콘솔의 API 키 화면에서 새 키를 만들고 쓸 수 있으면 지출 한도와 사용 범위 제한을 건다",
    "revoke": "같은 화면에서 옛 키를 비활성화하거나 지운다",
    "check": "옛 키로 읽기 전용 호출(모델 목록 등)을 불러 인증 거절(401 또는 403)이 오는지 본다",
    "audit": "제공사 사용량 화면이나 사용량 API로 노출 이후 1시간 단위 사용량을 내려받는다",
    "billing": "제공사 지원 창구에 무단 사용 구간과 증빙을 보내 청구 조정을 요청한다",
    "src": "출처: OWASP Secrets Management Cheat Sheet(키 교체와 폐기 일반 절차)",
}

LOCATION_STEPS = {
    "railway": "Railway 프로젝트 Variables에서 값을 새 키로 바꾸고 재배포한다",
    "vercel": "Vercel 프로젝트 Settings의 Environment Variables에서 값을 바꾸고 재배포한다",
    "github_actions": "GitHub 저장소 Settings의 Secrets and variables 아래 Actions에서 값을 바꾼다",
    "local": "로컬 .env 파일의 값을 바꾸고 커밋 대상에서 빠졌는지(.gitignore) 확인한다",
}


def _usage_rows(ledger, key_id: str, now) -> list[dict]:
    rows = [p for p in E.payloads(ledger, "usage_snapshot", now) if p.get("key_id") == key_id
            and isinstance(p.get("window_start"), str) and isinstance(p.get("window_end"), str)]
    return sorted(rows, key=lambda p: p.get("window_start", ""))


def kind_section(k: dict, ctx: dict) -> list[str]:
    """8차: 키 종류별 단계(서비스 계정 키 삭제와 새 키 발급, OAuth 시크릿 재발급, 액세스 키 비활성화와 STS 세션 무효화 등)와
    공식 문서. 일반 API 키는 위 공통 단계로 충분해 덧붙이지 않는다."""
    m = (ctx.get("rule") or {}).get("metrics") or {}
    kind = m.get("key_kind") or SEC.key_kind(k)
    ks = SEC.KIND_STEPS.get(kind) or {}
    if not ks.get("steps"):
        return []
    out = ["", f"## 키 종류별 단계: {SEC.KIND_KO.get(kind, kind)}({ks['response']} 위험 가중치 {SEC.weight(kind)})", ""]
    out += [f"{i}. {s}" for i, s in enumerate(ks["steps"], 1)]
    if ks.get("docs"):
        out += ["", "공식 문서:"] + [f"- {u}" for u in ks["docs"]]
    return out


def runbook(kind: str, ev, key_id: str, ctx: dict) -> tuple[str, str]:
    inv_keys, _ = E.inventory(ctx["ledger"], ev.at)
    k = inv_keys.get(key_id, {})
    prov = k.get("provider", "google")
    kk = ((ctx.get("rule") or {}).get("metrics") or {}).get("key_kind") or SEC.key_kind(k)
    # 8차: 서비스 계정, OAuth, 클라우드 액세스 키, 관리자 키는 제공사 API 키 절차가 맞지 않아 공통 단계에 종류별 단계를 붙인다
    st = PROVIDER_STEPS.get(prov, GENERIC_STEPS) if kk in ("api_key", "project_key", "restricted_public_key") else GENERIC_STEPS
    locs = (ctx["profile"].data.get("key_locations") or {}).get(key_id, [])
    loc_lines = [f"   - {LOCATION_STEPS.get(l, l)}." for l in locs] or ["   - 저장 위치 기록이 없어 장부의 위치 기록부터 채운다."]
    head = [f"# 키 교체 절차서: {key_id}", "",
            f"- 발생: {ev.at:%Y-%m-%d %H:%M}",
            f"- 제공사: {PROVIDER.get(prov, prov)}",
            f"- 프로젝트: {k.get('project')}",
            f"- 끝 4자리: {k.get('last4')}",
            f"- 지문: {k.get('fingerprint_sha256', '')[:12]}",
            f"- 저장 위치: {_and([ko(PLATFORM, l) for l in locs]) or '-'}",
            f"- 판단: {ko(REASON, ctx['final']['reason_code'])}",
            f"- 판단 이유: {ctx['rule']['explain']}", ""]
    if kind == "runbook_emergency":
        title = f"긴급 폐기 10단계({key_id})"
        steps = [
            f"키 식별: 지문 {k.get('fingerprint_sha256', '')[:12]}과 끝 4자리 {k.get('last4')}를 적고 처음 본 위치와 시각도 적는다. 원문은 적지 않는다.",
            f"살아 있는지 확인: 제공사 읽기 호출로 유효와 폐기 요청 수락 그리고 폐기 완료를 가른다. 지금 상태: {ko(LIVE, ctx.get('live_status', 'valid'))}.",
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
    body = head + [f"## {title}", ""] + [f"{i}. {s}" for i, s in enumerate(steps, 1)] + kind_section(k, ctx) + [
        "", "## 확인 항목", "", "- 재배포 뒤 오류율이 평소 수준인지", "- 옛 키로 들어온 요청이 0건인지", "",
        st["src"] + " 그리고 GitHub Docs의 Remediating a leaked secret"]
    return title, "\n".join(body) + "\n"


def cost_report(ev, key_id: str, ctx: dict) -> tuple[str, str]:
    ledger, now = ctx["ledger"], ev.at
    rows = _usage_rows(ledger, key_id, now)
    cur = ev.payload if ev.source == "usage_snapshot" else (rows[-1] if rows else None)
    if ev.source == "usage_snapshot" and all(r.get("window_start") != cur.get("window_start") for r in rows):
        rows.append(cur)
    inv_keys, _ = E.inventory(ledger, now)
    usual = max(1, E._num(inv_keys.get(key_id, {}).get("usual_hour_krw", 1), 1))
    jobs = [j for j in E.jobs(ledger, now) if j.get("key_id") == key_id]
    m = ctx["rule"]["metrics"]
    lines = [f"# 비용 원인 보고: {key_id}", "",
             f"- 발생: {now:%Y-%m-%d %H:%M}",
             f"- 판단: {ko(REASON, ctx['final']['reason_code'])}",
             f"- 결론: {ctx['rule']['explain']}",
             f"- 평소 1시간 비용: {usual:,}원(키 목록 기준)",
             f"- 예산 경보: {_and([ko(BUDGET_ALERT, a) for a in m.get('budget_alerts', [])]) or '-'}", "",
             "## 시간대별 비용", "", "| 구간 | 1시간 비용 | 평소 대비 | 요청 수 | 내 서버 요청 | 예정 작업 |", "|---|---|---|---|---|---|"]
    for r in rows:
        ws, we = S.parse_dt(r.get("window_start")), S.parse_dt(r.get("window_end"))
        if ws is None or we is None:  # 시각을 읽을 수 없는 줄은 표에서 뺀다
            continue
        job = next((j.get("title", "-") for j in jobs if datetime.fromisoformat(j["start"]) < we and datetime.fromisoformat(j["end"]) > ws), "-")
        cost = E._num(r.get("hour_cost_krw"))
        lines.append(f"| {r['window_start'][5:16].replace('T', ' ')}~{r['window_end'][11:16]} | {cost:,}원 | "
                     f"{cost / usual:.1f}배 | {E._num(r.get('requests')):,}건 | {E._num(r.get('server_requests')):,}건 | {job} |")
    if cur:
        models = {k: E._num(v) for k, v in (cur.get("models") if isinstance(cur.get("models"), dict) else {}).items()}
        top = max((models or {"(모델 기록 없음)": 0}).items(), key=lambda kv: kv[1])
        c0 = E._num(cur.get("hour_cost_krw"))
        lines += ["", "## 근거 3개", "",
                  f"1. 1시간 비용은 {c0:,}원으로 평소 {usual:,}원의 {c0 / usual:.1f}배다.",
                  f"2. 비용의 대부분은 {top[0]}({top[1]:,}원)에서 나왔다.",
                  f"3. 같은 구간 내 서버 요청은 {E._num(cur.get('server_requests')):,}건이고 예정 작업 대조 결과는 {m.get('job', '일치 없음')}이다."]
    lines += ["", "## 청구 조정 요청에 붙일 증빙", "", "- 이 보고서의 시간대별 표", "- 제공사 키별 사용량 내보내기(노출 이후 구간)",
              "- 내 서버 요청 기록(같은 구간)", "- 폐기와 한도 변경 실행 기록(에이전트 실행 기록 파일)"]
    return f"비용 원인 보고({key_id})", "\n".join(lines) + "\n"


def pr_draft(ev, ctx: dict) -> tuple[str, str, str]:
    p = ev.payload or {}
    repo, model, new = p.get("repo"), p.get("model"), p.get("replacement") or "새 모델"
    matches = [m for m in (p.get("matches") if isinstance(p.get("matches"), list) else [])
               if isinstance(m, dict) and isinstance(m.get("path"), str) and isinstance(m.get("line"), int) and isinstance(m.get("text"), str)]
    prof = ctx.get("profile")
    targets = set(((getattr(prof, "data", None) or {}).get("targets") or [])) if prof else set()
    why = check_pr_target(repo, [m.get("path") for m in matches], repo_root(repo), targets or None)
    if why:  # 저장소 이름과 파일 경로 검사(허용 목록, 상대 경로, 저장소 밖으로 풀리는 링크)
        raise OutputRefused("PR 초안 대상 거부: " + ", ".join(why))
    code = [m for m in matches if m.get("kind") == "code"]
    other = [m for m in matches if m.get("kind") != "code"]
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
    retire_at = str(p.get("retire_at") or "-")
    title = f"{model} {'종료(' + retire_at + ') 뒤 404 오류를 막으려고' if retired else '종료(' + retire_at + ')에 맞춰'} {new}로 교체"
    demo = ctx["rule"]["metrics"].get("demo_at", "")
    body = [f"# {title}", "",
            f"- 공지일: {p.get('announced_at', '-')}",
            f"- 출처: {p.get('url', '-')}",
            f"- 저장소: {repo}"] + ([f"- 다음 시연: {demo[:10]}"] if demo else []) + [
            "",
            "## 바꾸는 호출 위치", ""] + [f"- {m['path']} {m['line']}번째 줄: `{m['text']}`" for m in code] + [
            "", "## 제외한 언급(주석과 문서)", ""] + ([f"- {m['path']} {m['line']}번째 줄 ({ko(MATCH_KIND, m['kind'])})" for m in other] or ["- 없음"]) + [
            "", "## 오류 로그", ""] + ([f"- {e}" for e in (p.get("error_log") if isinstance(p.get("error_log"), list) else [])] or ["- 없음"]) + [
            "", "## 시연 전 시험", "", f"- [ ] {new}로 바꾼 뒤 주요 기능 1번씩 호출", "- [ ] 응답 형식과 길이 비교",
            "- [ ] 단가 차이 확인(연동 시 가격표 기준)", "", "## 변경(diff)", "", "```diff", "".join(diffs).rstrip(), "```"]
    return title, "\n".join(body) + "\n", "".join(diffs)


def make(final: dict, ev, ctx: dict) -> list[dict]:
    """판정에 맞는 결과물을 out/<run>/deliverables/ 에 쓴다."""
    rule = ctx["rule"]
    d = ctx["out_dir"] / "deliverables"
    if d.is_symlink():
        raise OutputRefused("deliverables 가 심볼릭 링크")
    d.mkdir(exist_ok=True)
    key = (rule.get("metrics") or {}).get("key_id") or (ev.payload or {}).get("key_id")
    key = key if isinstance(key, str) and key else None
    out = []
    for kind in rule.get("outputs", []):
        try:
            out += _make_one(kind, ev, ctx, d, key)
        except OutputRefused as e:
            ctx.setdefault("refused", []).append(f"{kind}: {e}")
        except (KeyError, TypeError, ValueError, AttributeError, IndexError) as e:  # 처음 보는 사건 종류라 결과물에 필요한 칸이 없다
            ctx.setdefault("refused", []).append(f"{kind}: 필요한 칸 없음({e})")
    if ctx.get("refused") and not out:  # 하나도 못 만들었으면 출력 방어(OutputGuardAdapter)가 거부로 기록한다
        raise OutputRefused("; ".join(ctx["refused"]))
    return out


def _make_one(kind: str, ev, ctx: dict, d: Path, key) -> list[dict]:
    out = []
    if kind.startswith("runbook") and key:
        title, text = runbook(kind, ev, key, ctx)
        path = d / f"{ev.id}_runbook_{key}.md"
        write_nofollow(path, text)
        out.append({"kind": "runbook", "variant": kind.split("_")[1], "title": title, "path": str(path.relative_to(ctx["out_dir"]))})
    elif kind == "cost_report" and key:
        title, text = cost_report(ev, key, ctx)
        path = d / f"{ev.id}_cost_{key}.md"
        write_nofollow(path, text)
        out.append({"kind": "cost_report", "title": title, "path": str(path.relative_to(ctx["out_dir"]))})
    elif kind == "pr_draft":
        title, text, diff = pr_draft(ev, ctx)
        path = d / f"{ev.id}_pr_{(ev.payload or {}).get('repo')}.md"
        write_nofollow(path, text)
        write_nofollow(path.with_suffix(".diff"), diff)
        out.append({"kind": "pr_draft", "title": title, "path": str(path.relative_to(ctx["out_dir"])),
                    "diff_path": str(path.with_suffix(".diff").relative_to(ctx["out_dir"]))})
    return out
