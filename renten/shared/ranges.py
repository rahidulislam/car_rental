"""Converting ``DateRange`` to and from PostgreSQL ``tstzrange`` values."""

from __future__ import annotations

from datetime import datetime

from psycopg.types.range import Range

from renten.shared.periods import DateRange

HALF_OPEN = "[)"


def to_tstzrange(period: DateRange) -> Range[datetime]:
    return Range(period.start, period.end, HALF_OPEN)


def from_tstzrange(value: Range[datetime]) -> DateRange:
    if value.isempty or value.lower is None or value.upper is None:
        raise ValueError("expected a bounded, non-empty range")
    if value.bounds != HALF_OPEN:
        raise ValueError(f"expected [) bounds, got {value.bounds}")
    return DateRange(value.lower, value.upper)
