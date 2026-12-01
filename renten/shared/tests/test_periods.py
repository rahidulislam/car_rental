from datetime import UTC, datetime, timedelta, timezone

import pytest

from renten.shared.periods import DateRange

DHAKA = timezone(timedelta(hours=6))


def at(hour: int, day: int = 1) -> datetime:
    return datetime(2026, 12, day, hour, tzinfo=DHAKA)


def test_period_is_half_open() -> None:
    period = DateRange(at(10), at(12))

    assert period.contains(at(10))
    assert period.contains(at(11))
    assert not period.contains(at(12))
    assert period.duration == timedelta(hours=2)


def test_back_to_back_periods_do_not_overlap() -> None:
    morning = DateRange(at(8), at(10))
    late_morning = DateRange(at(10), at(12))

    assert not morning.overlaps(late_morning)
    assert not late_morning.overlaps(morning)


@pytest.mark.parametrize(
    ("start", "end"),
    [(9, 11), (11, 13), (10, 12), (9, 13), (10, 11)],
)
def test_any_shared_moment_is_an_overlap(start: int, end: int) -> None:
    assert DateRange(at(10), at(12)).overlaps(DateRange(at(start), at(end)))


def test_overlap_compares_instants_across_timezones() -> None:
    dhaka = DateRange(at(10), at(12))  # 04:00-06:00 UTC
    utc = DateRange(
        datetime(2026, 12, 1, 5, tzinfo=UTC), datetime(2026, 12, 1, 7, tzinfo=UTC)
    )

    assert dhaka.overlaps(utc)


def test_encloses() -> None:
    season = DateRange(at(0, day=1), at(0, day=31))

    assert season.encloses(DateRange(at(10, day=5), at(10, day=8)))
    assert season.encloses(season)
    assert not season.encloses(DateRange(at(10, day=30), at(10, day=31)))


@pytest.mark.parametrize(("start", "end"), [(12, 10), (10, 10)])
def test_empty_or_reversed_periods_are_refused(start: int, end: int) -> None:
    with pytest.raises(ValueError, match="before"):
        DateRange(at(start), at(end))


def test_naive_datetimes_are_refused() -> None:
    naive = datetime(2026, 12, 1, 10)

    with pytest.raises(ValueError, match="timezone-aware"):
        DateRange(naive, at(12))
    with pytest.raises(ValueError, match="timezone-aware"):
        DateRange(at(10), at(12)).contains(naive)
