"""가상 시계. 코드 어디에서도 datetime.now()를 직접 부르지 않는다."""
from __future__ import annotations

from datetime import datetime


class VirtualClock:
    def __init__(self) -> None:
        self._now: datetime | None = None

    def set(self, dt: datetime) -> None:
        if self._now and dt < self._now:
            raise ValueError(f"시계는 뒤로 가지 않는다: {dt} < {self._now}")
        self._now = dt

    def now(self) -> datetime:
        if self._now is None:
            raise RuntimeError("재생 전에는 시각이 없다")
        return self._now
