"""원문을 한 줄에 사실 1개씩 쓰는 글로 바꾼다. 근거 인용 검증의 기준이 된다."""
from __future__ import annotations

from akg_labels import (KEY_STATUS, MATCH_KIND, PLATFORM, PROVIDER_ACTION, PROVIDER_PRODUCT as PROVIDER, REPO_STATUS,
                        SECRET_TYPE, TOOL, VALIDITY, ko)


def won(n) -> str:
    return f"{int(n):,}원"


def kind(p: dict) -> str:
    if "keys" in p and "repos" in p:
        return "key_inventory"
    if "jobs" in p:
        return "calendar"
    if "fingerprint_sha256" in p or "secret" in p:
        return "secret_scan"
    if "hour_cost_krw" in p:
        return "usage_snapshot"
    if "retire_at" in p:
        return "deprecation_notice"
    if "platform" in p:
        return "platform_notice"
    if "request_event" in p:
        return "user_reply"
    if "alert_item" in p:
        return "alert_tick"
    if "opened_at" in p:
        return "external_alert"
    return "unknown"


def secret_scan(p: dict) -> str:
    vis = "공개" if p.get("visibility") == "public" else "비공개"
    return "\n".join([
        f"깃허브 비밀값 경보 #{p['alert_number']}",
        f"저장소: {p['repo']} ({vis})",
        f"파일: {p['path']} {p['line']}번째 줄",
        f"커밋: {p['commit']} \"{p['commit_message']}\"",
        f"비밀값 종류: {ko(SECRET_TYPE, p.get('secret_type'))}",
        f"비밀값: {p.get('secret_masked', '(가림)')} (가림)",
        f"지문(SHA256 앞 12자리): {p.get('fingerprint_sha256', '')[:12]}",
        f"키 상태: {ko(VALIDITY, p['validity'])}",
        f"공개 유출 기록: {'있음' if p.get('publicly_leaked') else '없음'}",
    ])


def usage_snapshot(p: dict) -> str:
    models = ", ".join(f"{m} {won(v)}" for m, v in p["models"].items())
    return "\n".join([
        f"사용량 스냅샷({PROVIDER.get(p['provider'], p['provider'])})",
        f"키: {p['key_id']} (끝 4자리 {p['key_last4']})",
        f"구간: {p['window_start'][:16].replace('T', ' ')}~{p['window_end'][11:16]}",
        f"1시간 비용: {won(p['hour_cost_krw'])}",
        f"요청 수: {p['requests']:,}건",
        f"모델별: {models}",
        f"오늘 누적 비용: {won(p['day_to_date_krw'])}",
        f"이번 달 누적 비용: {won(p['month_to_date_krw'])}",
        f"내 서버 요청 수(같은 구간): {p['server_requests']:,}건",
    ])


def deprecation_notice(p: dict) -> str:
    st = ko(REPO_STATUS, p["repo_status"])
    kinds = MATCH_KIND
    out = [
        f"모델 폐기 공지({PROVIDER.get(p['provider'], p['provider'])})",
        f"모델: {p['model']}",
        f"종료일: {p['retire_at']}",
        f"공지일: {p['announced_at']}",
        f"권장 대체: {p['replacement']}",
        f"출처: {p['url']}",
        f"저장소 대조: {p['repo']} ({st})",
    ]
    out += [f"호출 위치: {m['path']} {m['line']}번째 줄 ({kinds[m['kind']]}) {m['text']}" for m in p["matches"]]
    out += [f"오류 로그: {e}" for e in p.get("error_log", [])]
    return "\n".join(out)


def platform_notice(p: dict) -> str:
    return "\n".join([f"메일: {ko(PLATFORM, p['platform'])} 보안 공지", f"보낸 곳: {p['from']}", f"제목: {p['subject']}", "", p["body"]])


def user_reply(p: dict) -> str:
    resp = {"reject": "거절", "approve": "승인"}.get(p["response"], p["response"])
    return "\n".join([f"승인 요청 응답({ko(TOOL, p['action'])})", f"키: {p['key_id']}",
                      f"응답: {resp}", f"사유: {p.get('message', '')}"])


def external_alert(p: dict) -> str:
    return "\n".join([f"외부 경보: {p['tool']}", f"키: {p['key_id']}", f"받은 시각: {p['opened_at'][:16].replace('T', ' ')}",
                      f"요약: {p['summary']}", f"청구: {p.get('billing_note') or '-'}",
                      f"제공사 조치: {ko(PROVIDER_ACTION, p.get('action_taken'))}"])


def alert_tick(p: dict) -> str:
    mins = int(p.get("elapsed_minutes", 0))
    h, mm = divmod(mins, 60)
    el = f"{h}시간" + (f" {mm}분" if mm else "")
    return "\n".join([f"{p['check']}: {p['key_id']} 키 비용 경보", f"키: {p['key_id']}", f"경보 받은 지: {el}",
                      f"점검 시각: {p['checked_at'][:16].replace('T', ' ')}"])


def key_inventory(p: dict) -> str:
    out = ["내 키 목록"]
    for k in p["keys"]:
        out.append(f"키 {k['key_id']}: {PROVIDER.get(k['provider'], k['provider'])}, 프로젝트 {k['project']}, 상태 {ko(KEY_STATUS, k['status'])}, "
                   f"끝 4자리 {k['last4']}, 평소 1시간 {won(k['usual_hour_krw'])}, 평소 하루 {won(k['usual_day_krw'])}"
                   + (f", 폐기일 {k['revoked_at']}" if k.get("revoked_at") else "")
                   + (f", 제한 {_restr(k['restrictions'])}" if k.get("restrictions") else ""))
    for r in p["repos"]:
        out.append(f"저장소 {r['repo']}: {'공개' if r['visibility'] == 'public' else '비공개'}, "
                   f"{ko(REPO_STATUS, r['status'])}" + (f", 남의 저장소 {r['fork_of']} 의 포크" if r.get("fork_of") else ""))
    return "\n".join(out)


def _restr(r: dict) -> str:
    app, apis = r.get("application") or "none", r.get("apis") or "none"
    return f"앱 {'없음' if app == 'none' else app}, API {'없음' if apis == 'none' else ', '.join(apis) if isinstance(apis, list) else apis}"


def calendar(p: dict) -> str:
    return "\n".join(["내 작업 일정"] + [f"작업: {j['title']} {j['start'][:16].replace('T', ' ')}~{j['end'][11:16]} "
                                       f"(프로젝트 {j['project']}, 키 {j['key_id']})"
                                       + (f", 만든 사람 {j['organizer']}" if j.get("organizer") not in (None, "", "self") else "")
                                       for j in p["jobs"]])


def render(p: dict) -> str:
    fn = globals().get(kind(p))
    return fn(p) if fn else str(p)
