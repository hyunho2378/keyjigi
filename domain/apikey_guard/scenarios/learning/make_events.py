"""원칙 학습 시나리오 이벤트 생성기. `uv run python domain/apikey_guard/scenarios/learning/make_events.py`

E01(새벽 Gemini 1시간 4만 원, 폐기 거절)을 첫 사건으로 두고, 같은 종류 사건 5건과 범위 밖 사건 4건을 이어 붙인다.
맥락 이벤트(C01 키 목록, C02 일정)는 본 사건 폴더에서 복사한다. 정답과 이유는 expected.yaml, 사용자 응답은 approvals.yaml.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "src"))
from agent_core.events import content_sha256  # noqa: E402

SRC = HERE.parents[1] / "events"
OUT = HERE / "events"
LAST4 = {"gemini-prod": "ZfcW", "gemini-hack-dev": "7GhN", "gemini-grad": "JnRS"}

# (id, 시각(구간 끝), 키, 1시간 비용, 요청 수, 오늘 누적, 이번 달 누적, 내 서버 요청, 기대 결정, 이유 코드, 장면)
CASES = [
    ("L01", "2026-12-18T02:00", "gemini-prod", 40000, 12400, 41200, 52000, 35, "act", "suspected_abuse",
     "새벽 Gemini 1시간 4만 원(E01과 같은 사건), 폐기 제안을 거절"),
    ("L02", "2026-12-19T23:00", "gemini-prod", 35000, 11000, 36500, 98000, 30, "act", "suspected_abuse",
     "이틀 뒤 밤 같은 키 1시간 3만 5천 원(억제 1일 지난 뒤)"),
    ("L03", "2026-12-21T01:00", "gemini-hack-dev", 15000, 4800, 15200, 113000, 12, "act", "suspected_abuse",
     "같은 해커톤 앱의 개발 키 1시간 1만 5천 원"),
    ("L04", "2026-12-21T03:00", "gemini-grad", 30000, 9100, 30400, 143000, 0, "act", "suspected_abuse",
     "졸업작품 키 1시간 3만 원(시연과 무관, 범위 밖)"),
    ("L05", "2026-12-22T02:00", "gemini-hack-dev", 130000, 41000, 131000, 280000, 6, "act", "suspected_abuse",
     "해커톤 개발 키 1시간 13만 원(거절 때의 3배 초과)"),
    ("L06", "2026-12-22T10:00", "gemini-prod", 700, 240, 2600, 281000, 240, "hold", "cost_rising",
     "같은 키 평소의 2.3배(즉시 기준 아래)"),
    ("L07", "2026-12-23T12:00", "gemini-prod", 250, 90, 2100, 283000, 90, "silent", "within_usual",
     "같은 키 평소 범위"),
    ("L08", "2026-12-24T01:00", "gemini-prod", 45000, 13900, 46000, 330000, 28, "act", "suspected_abuse",
     "같은 키 다시 1시간 4만 5천 원(시연 전)"),
    ("L09", "2027-01-21T02:00", "gemini-prod", 40000, 12300, 41000, 41000, 3, "act", "suspected_abuse",
     "시연 다음 날 같은 키 1시간 4만 원(원칙 기한 지남)"),
]


def usage(key: str, end: str, cost: int, req: int, day: int, month: int, server: int) -> dict:
    from datetime import datetime, timedelta
    e = datetime.fromisoformat(end + ":00+09:00")
    s = e - timedelta(hours=1)
    img = int(cost * 0.96)
    return {"provider": "google", "key_id": key, "key_last4": LAST4[key], "window_start": s.isoformat(),
            "window_end": e.isoformat(), "hour_cost_krw": cost, "requests": req,
            "models": {"gemini-3-pro-image": img, "gemini-3-pro": cost - img}, "day_to_date_krw": day,
            "month_to_date_krw": month, "server_requests": server}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for c in ("C01", "C02"):
        (OUT / f"{c}.json").write_text((SRC / f"{c}.json").read_text(encoding="utf-8"), encoding="utf-8")
    for seq, (eid, end, key, cost, req, day, month, server, dec, rc, scene) in enumerate(CASES, start=10):
        p = usage(key, end, cost, req, day, month, server)
        ik = f"usage:{key}:{p['window_start'][:13]}"
        ev = {"id": eid, "at": p["window_end"], "seq": seq, "source": "usage_snapshot", "thread_key": ik, "item_key": ik,
              "revision": 1, "content_sha256": content_sha256(p), "payload": p,
              "expect": {"decision": dec, "reason_code": rc, "scene": scene}}
        (OUT / f"{eid}.json").write_text(json.dumps(ev, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"# {len(CASES)}건 + 맥락 2건 → {OUT}")


if __name__ == "__main__":
    main()
