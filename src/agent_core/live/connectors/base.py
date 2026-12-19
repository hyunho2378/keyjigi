"""커넥터 공통 규약.

커넥터는 `poll(cursor)` 1번에 새 원문(RawItem) 목록과 다음 커서를 돌려준다. 재시도와 백오프, 속도 제한은
HttpClient 와 감시 루프(watcher)가 맡고, 커서는 감시 루프가 처리 성공 뒤에만 저장한다.
비밀값 원문은 RawItem.payload["secret"] 에만 잠깐 있고, 정규화(normalize)에서 지문과 끝 4자리로 바뀐다.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RawItem:
    item_key: str
    revision: int
    at: str                       # 원문 시각(ISO, +09:00)
    source: str                   # 파이프라인 source 이름(secret_scan, usage_snapshot, deprecation_notice, calendar, key_inventory)
    payload: dict
    raw: bytes | str = b""        # 해시 장부용 원문(해시만 남는다)
    masked_body: str = ""         # 해시 장부에 남길 가린 본문
    secrets: list[str] = field(default_factory=list)  # 찾은 비밀값 지문(SHA256)


@dataclass
class PollResult:
    items: list[RawItem]
    cursor: dict
    http_status: int | None = None
    rate_remaining: int | None = None
    note: str = ""
    meta: dict = field(default_factory=dict)


class ConnectorUnavailable(Exception):
    """권한 없음, 기능 꺼짐처럼 재시도해도 소용없는 상태. 감시 루프는 상태만 표시하고 다음 주기에 다시 본다."""

    def __init__(self, status: str, reason: str, http_status: int | None = None):
        super().__init__(reason)
        self.status, self.reason, self.http_status = status, reason, http_status


class Connector:
    name = "base"
    interval_s = 300

    def __init__(self, cfg: dict | None = None):
        self.cfg = cfg or {}
        self.interval_s = int(self.cfg.get("interval_s", self.interval_s))

    def enabled(self) -> tuple[bool, str]:
        return bool(self.cfg.get("enabled", True)), "" if self.cfg.get("enabled", True) else "설정에서 끔"

    def poll(self, cursor: dict) -> PollResult:  # pragma: no cover - 하위 클래스가 구현
        raise NotImplementedError
