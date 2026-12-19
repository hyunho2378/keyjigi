"""사용자 프로필(YAML): 명시 규칙과 선호, 받는 사람 허용 목록."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from pathlib import Path

import yaml


@dataclass
class Profile:
    id: str
    data: dict

    @classmethod
    def load(cls, path: Path) -> "Profile":
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return cls(id=str(data.get("id", path.stem)), data=data)

    @property
    def rules(self) -> list[dict]:
        return self.data.get("rules") or []

    @property
    def preferences(self) -> dict:
        return self.data.get("preferences") or {}

    @property
    def contact_addrs(self) -> set[str]:
        """외부 행동 대상 허용 목록: contacts 주소와 targets(예: 키 ID, 저장소 이름)."""
        return {c["addr"] for c in self.data.get("contacts") or []} | set(self.data.get("targets") or [])

    def muted_by(self, sender: str) -> str | None:
        for r in self.rules:
            if r.get("type") == "mute_sender" and r.get("sender") == sender:
                return r["id"]
        return None

    def quiet_rule(self, now: datetime, due: datetime | None) -> str | None:
        """지금이 조용한 시간이고 마감이 멀면 규칙 ID를 돌려준다."""
        for r in self.rules:
            if r.get("type") != "quiet_hours":
                continue
            start, end = time.fromisoformat(r["start"]), time.fromisoformat(r["end"])
            t = now.time()
            inside = (start <= t or t < end) if start > end else (start <= t < end)
            if not inside:
                continue
            limit = timedelta(hours=r.get("except_due_within_hours", 0))
            if due is not None and due - now <= limit:
                continue
            return r["id"]
        return None
