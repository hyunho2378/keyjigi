"""이벤트 파일 읽기와 해시, 재생 순서."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

REQUIRED = ["id", "at", "seq", "source", "thread_key", "item_key", "revision",
            "content_sha256", "payload"]  # expect 는 선택(처음 보는 사건은 정답을 따로 둔다)


def canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def content_sha256(payload: dict) -> str:
    return hashlib.sha256(canonical(payload)).hexdigest()


@dataclass
class Event:
    id: str
    at: datetime
    seq: int
    source: str
    thread_key: str
    item_key: str
    revision: int
    content_sha256: str
    payload: dict
    expect: dict = field(default_factory=dict)
    path: Path | None = None
    payload_raw_ok: bool | None = None

    @property
    def hash_ok(self) -> bool:
        return self.content_sha256 == content_sha256(self.payload)


def load_event(path: Path) -> Event:
    raw = json.loads(path.read_text(encoding="utf-8"))
    missing = [k for k in REQUIRED if k not in raw]
    if missing:
        raise ValueError(f"{path.name}: 필드 없음 {missing}")
    return Event(
        id=raw["id"], at=datetime.fromisoformat(raw["at"]), seq=int(raw["seq"]),
        source=raw["source"], thread_key=raw["thread_key"], item_key=raw["item_key"],
        revision=int(raw["revision"]), content_sha256=raw["content_sha256"],
        payload=raw["payload"], expect=raw.get("expect") or {}, path=path,
    )


def load_events(events_dir: Path) -> list[Event]:
    evs = [load_event(p) for p in sorted(events_dir.glob("*.json"))]
    return sorted(evs, key=lambda e: (e.at, e.seq))


def rehash(events_dir: Path) -> list[str]:
    changed = []
    for p in sorted(events_dir.glob("*.json")):
        raw = json.loads(p.read_text(encoding="utf-8"))
        h = content_sha256(raw["payload"])
        if raw.get("content_sha256") != h:
            raw["content_sha256"] = h
            p.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            changed.append(p.name)
    return changed
