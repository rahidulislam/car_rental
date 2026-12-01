import re
from datetime import UTC, datetime, timedelta

import pytest

from renten.rental.bookings.domain import (
    ACTIVE_STATUSES,
    CLEANING_BUFFER,
    BookingStatus,
    InvalidTransition,
    buffered,
    check_transition,
    new_booking_ref,
)
from renten.shared.periods import DateRange

S = BookingStatus
ALLOWED = {
    (S.HELD, S.CONFIRMED),
    (S.HELD, S.EXPIRED),
    (S.CONFIRMED, S.CANCELLED),
    (S.CONFIRMED, S.PICKED_UP),
    (S.PICKED_UP, S.RETURNED),
    (S.RETURNED, S.CLOSED),
}


@pytest.mark.parametrize("current", list(S))
@pytest.mark.parametrize("new", list(S))
def test_only_the_designed_transitions_are_allowed(
    current: BookingStatus, new: BookingStatus
) -> None:
    if (current, new) in ALLOWED:
        check_transition(current, new)
    else:
        with pytest.raises(InvalidTransition):
            check_transition(current, new)


def test_only_held_confirmed_and_picked_up_occupy_the_vehicle() -> None:
    assert ACTIVE_STATUSES == {S.HELD, S.CONFIRMED, S.PICKED_UP}


def test_cleaning_buffer_is_added_after_return_only() -> None:
    start = datetime(2026, 12, 1, 10, tzinfo=UTC)
    period = DateRange(start, start + timedelta(days=2))

    assert buffered(period) == DateRange(start, period.end + CLEANING_BUFFER)
    assert CLEANING_BUFFER == timedelta(hours=2)


def test_booking_refs_are_readable_and_distinct() -> None:
    refs = {new_booking_ref() for _ in range(500)}

    assert len(refs) == 500
    assert all(re.fullmatch(r"BK-[A-HJKMNP-Z2-9]{8}", ref) for ref in refs)
