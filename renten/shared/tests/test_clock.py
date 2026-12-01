from datetime import UTC, datetime, timedelta

import pytest

from renten.shared.clock import FixedClock, SystemClock


def test_system_clock_is_timezone_aware() -> None:
    assert SystemClock().now().utcoffset() == timedelta(0)


def test_fixed_clock_moves_only_when_told() -> None:
    start = datetime(2026, 12, 1, 10, tzinfo=UTC)
    clock = FixedClock(start)

    assert clock.now() == clock.now() == start
    clock.advance(timedelta(minutes=15))
    assert clock.now() == start + timedelta(minutes=15)
    clock.set(start)
    assert clock.now() == start


def test_fixed_clock_refuses_naive_time() -> None:
    with pytest.raises(ValueError):
        FixedClock(datetime(2026, 12, 1, 10))
