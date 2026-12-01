"""Half-open time periods, ``[start, end)``, matching PostgreSQL ``tstzrange``.

A booking that ends at 10:00 and one that starts at 10:00 do not overlap.
Counting rental days from a period is a pricing rule, not a kernel one.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta


def _require_aware(value: datetime, name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")


@dataclass(frozen=True, slots=True)
class DateRange:
    """A non-empty period from ``start`` (included) to ``end`` (excluded)."""

    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        _require_aware(self.start, "start")
        _require_aware(self.end, "end")
        if self.start >= self.end:
            raise ValueError("start must be before end")

    @property
    def duration(self) -> timedelta:
        return self.end - self.start

    def contains(self, moment: datetime) -> bool:
        _require_aware(moment, "moment")
        return self.start <= moment < self.end

    def overlaps(self, other: DateRange) -> bool:
        return self.start < other.end and other.start < self.end

    def encloses(self, other: DateRange) -> bool:
        return self.start <= other.start and other.end <= self.end
