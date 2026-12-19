"""캘린더 .ics 파일 커넥터. 예정 작업(배치, 평가)을 calendar 맥락 원문으로 넣는다.

VEVENT 의 SUMMARY, DTSTART, DTEND 와 키 표시(X-KEYJIGI-KEY 또는 DESCRIPTION 의 `key: <키ID>`),
프로젝트 표시(X-KEYJIGI-PROJECT 또는 `project: <이름>`)를 읽는다. 줄 접기(RFC 5545)와 TZID, UTC(Z), 날짜만 있는 값을 처리한다.
커서는 파일 해시다. 바뀌었을 때만 새 리비전을 만든다.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .base import Connector, PollResult, RawItem

KST = timezone(timedelta(hours=9))


def _unfold(text: str) -> list[str]:
    out: list[str] = []
    for line in text.replace("\r\n", "\n").split("\n"):
        if line[:1] in (" ", "\t") and out:
            out[-1] += line[1:]
        else:
            out.append(line)
    return out


def _dt(value: str, params: dict) -> datetime:
    v = value.strip()
    if re.fullmatch(r"\d{8}", v):
        return datetime.strptime(v, "%Y%m%d").replace(tzinfo=KST)
    if v.endswith("Z"):
        return datetime.strptime(v, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).astimezone(KST)
    tz = ZoneInfo(params["TZID"]) if params.get("TZID") else KST
    return datetime.strptime(v, "%Y%m%dT%H%M%S").replace(tzinfo=tz).astimezone(KST)


def parse_ics(text: str) -> list[dict]:
    jobs, cur = [], None
    for line in _unfold(text):
        if line == "BEGIN:VEVENT":
            cur = {}
            continue
        if line == "END:VEVENT" and cur is not None:
            if "start" in cur:
                desc = cur.get("description", "")
                key = cur.get("x-keyjigi-key") or (re.search(r"key:\s*([\w\-]+)", desc) or [None, None])[1]
                proj = cur.get("x-keyjigi-project") or (re.search(r"project:\s*([\w\-]+)", desc) or [None, None])[1]
                jobs.append({"title": cur.get("summary", "(제목 없음)"), "project": proj or "-", "key_id": key or "-",
                             "start": cur["start"].isoformat(), "end": (cur.get("end") or cur["start"] + timedelta(hours=1)).isoformat(),
                             "uid": cur.get("uid", "")})
            cur = None
            continue
        if cur is None or ":" not in line:
            continue
        name, value = line.split(":", 1)
        parts = name.split(";")
        key = parts[0].upper()
        params = dict(p.split("=", 1) for p in parts[1:] if "=" in p)
        if key in ("DTSTART", "DTEND"):
            cur["start" if key == "DTSTART" else "end"] = _dt(value, params)
        elif key in ("SUMMARY", "DESCRIPTION", "UID", "X-KEYJIGI-KEY", "X-KEYJIGI-PROJECT"):
            cur[key.lower()] = value.replace("\\n", "\n").replace("\\,", ",").strip()
    return sorted(jobs, key=lambda j: j["start"])


class CalendarICS(Connector):
    name = "calendar_ics"
    interval_s = 300

    def __init__(self, cfg: dict | None = None):
        super().__init__(cfg)
        self.path = Path(self.cfg["path"]).expanduser() if self.cfg.get("path") else None

    def enabled(self) -> tuple[bool, str]:
        ok, why = super().enabled()
        if not ok:
            return ok, why
        if not self.path or not self.path.exists():
            return False, f".ics 파일 없음({self.path})"
        return True, ""

    def poll(self, cursor: dict) -> PollResult:
        data = self.path.read_bytes()
        h = hashlib.sha256(data).hexdigest()
        if cursor.get("sha256") == h:
            return PollResult(items=[], cursor=cursor, note="바뀐 것 없음")
        jobs = parse_ics(data.decode("utf-8", errors="replace"))
        rev = int(cursor.get("revision", 0)) + 1
        now = datetime.now(KST).isoformat(timespec="seconds")
        item = RawItem(item_key=f"calendar:{self.path.name}", revision=rev, at=now, source="calendar",
                       payload={"jobs": [{k: j[k] for k in ("title", "project", "key_id", "start", "end")} for j in jobs]},
                       raw=data, masked_body="\n".join(f"{j['title']} {j['start']}~{j['end']} {j['key_id']}" for j in jobs))
        return PollResult(items=[item], cursor={"sha256": h, "revision": rev}, note=f"작업 {len(jobs)}건")
