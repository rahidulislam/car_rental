"""Fleet rules. Pure Python: no Django imports (import-linter)."""

from __future__ import annotations

import re
import unicodedata
from enum import StrEnum
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from renten.shared.errors import DomainError

EARLIEST_MODEL_YEAR = 1980


class VehicleKind(StrEnum):
    SEDAN = "SEDAN"
    SUV = "SUV"
    MICROBUS = "MICROBUS"
    PREMIUM = "PREMIUM"


class Transmission(StrEnum):
    MANUAL = "MANUAL"
    AUTOMATIC = "AUTOMATIC"


class Fuel(StrEnum):
    PETROL = "PETROL"
    OCTANE = "OCTANE"
    DIESEL = "DIESEL"
    CNG = "CNG"
    HYBRID = "HYBRID"
    ELECTRIC = "ELECTRIC"


class VehicleStatus(StrEnum):
    ACTIVE = "ACTIVE"  # rentable
    IN_SERVICE = "IN_SERVICE"  # out of service until further notice
    RETIRED = "RETIRED"  # sold or scrapped; final


class BlockReason(StrEnum):
    MAINTENANCE = "MAINTENANCE"
    MANUAL = "MANUAL"


class InvalidStatusChange(DomainError):
    pass


class InvalidRegistration(DomainError):
    pass


class InvalidVehicleData(DomainError):
    pass


_ALLOWED_STATUS_CHANGES: dict[VehicleStatus, frozenset[VehicleStatus]] = {
    VehicleStatus.ACTIVE: frozenset({VehicleStatus.IN_SERVICE, VehicleStatus.RETIRED}),
    VehicleStatus.IN_SERVICE: frozenset({VehicleStatus.ACTIVE, VehicleStatus.RETIRED}),
    VehicleStatus.RETIRED: frozenset(),
}


def allowed_status_changes(current: VehicleStatus) -> list[VehicleStatus]:
    """The statuses a vehicle may move to next, in declaration order."""
    allowed = _ALLOWED_STATUS_CHANGES[current]
    return [status for status in VehicleStatus if status in allowed]


def check_status_change(current: VehicleStatus, new: VehicleStatus) -> None:
    if new not in _ALLOWED_STATUS_CHANGES[current]:
        raise InvalidStatusChange(f"{current} -> {new} is not allowed")


_BENGALI_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_SEPARATORS = re.compile(r"[\s\-–—./]+")
# Zero-width characters Bengali keyboards insert; invisible but not equal.
_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"))


def registration_key(raw: str) -> str:
    """The form used to detect duplicates: ``"Dhaka Metro-Ga ১২-৩৪৫৬"`` and
    ``"DHAKA METRO GA 12 3456"`` are the same vehicle.

    Unicode form and zero-width characters are normalised too. No plate
    format is enforced; that is the owner's decision. A plate written once
    in Latin and once in Bengali script still yields two keys.
    """
    text = unicodedata.normalize("NFKC", raw).translate(_ZERO_WIDTH)
    key = _SEPARATORS.sub(" ", text.translate(_BENGALI_DIGITS)).strip().upper()
    if not key:
        raise InvalidRegistration("registration number is empty")
    return key


def check_model_year(year: int, current_year: int) -> None:
    if not EARLIEST_MODEL_YEAR <= year <= current_year + 1:
        raise InvalidVehicleData(
            f"model year must be between {EARLIEST_MODEL_YEAR} and {current_year + 1}"
        )


def check_odometer(current_km: int, new_km: int) -> None:
    if new_km < current_km:
        raise InvalidVehicleData(
            f"odometer cannot go back from {current_km} km to {new_km} km"
        )


MAX_SEATS = 60  # a full-size coach
MAX_BAGS = 30


def check_car_type(name: str, seats: int, bags: int) -> None:
    """A car type needs a name, 1 to ``MAX_SEATS`` seats and a sane number
    of bags."""
    if not name.strip():
        raise InvalidVehicleData("a car type needs a name")
    if not 1 <= seats <= MAX_SEATS:
        raise InvalidVehicleData(f"seats must be 1 to {MAX_SEATS}")
    if not 0 <= bags <= MAX_BAGS:
        raise InvalidVehicleData(f"bags must be 0 to {MAX_BAGS}")


def check_timezone(name: str) -> None:
    try:
        ZoneInfo(name)
    except ZoneInfoNotFoundError, ValueError:
        raise InvalidVehicleData(f"unknown timezone {name!r}") from None
