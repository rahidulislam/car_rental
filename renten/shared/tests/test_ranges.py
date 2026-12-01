from datetime import UTC, datetime

import pytest
from psycopg.types.range import Range

from renten.shared.periods import DateRange
from renten.shared.ranges import from_tstzrange, to_tstzrange

START = datetime(2026, 12, 1, 4, tzinfo=UTC)
END = datetime(2026, 12, 3, 4, tzinfo=UTC)


def test_round_trip_keeps_the_period_half_open() -> None:
    period = DateRange(START, END)

    stored = to_tstzrange(period)

    assert (stored.lower, stored.upper, stored.bounds) == (START, END, "[)")
    assert from_tstzrange(stored) == period


@pytest.mark.parametrize(
    "value",
    [Range(START, END, "[]"), Range(START, None), Range(empty=True)],
)
def test_ranges_that_are_not_a_daterange_are_refused(value: Range[datetime]) -> None:
    with pytest.raises(ValueError):
        from_tstzrange(value)
