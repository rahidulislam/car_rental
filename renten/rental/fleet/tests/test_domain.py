import pytest

from renten.rental.fleet.domain import (
    InvalidRegistration,
    InvalidStatusChange,
    InvalidVehicleData,
    VehicleStatus,
    check_model_year,
    check_odometer,
    check_status_change,
    check_timezone,
    registration_key,
)

ACTIVE, IN_SERVICE, RETIRED = VehicleStatus


@pytest.mark.parametrize(
    ("current", "new"),
    [
        (ACTIVE, IN_SERVICE),
        (IN_SERVICE, ACTIVE),
        (ACTIVE, RETIRED),
        (IN_SERVICE, RETIRED),
    ],
)
def test_allowed_status_changes(current: VehicleStatus, new: VehicleStatus) -> None:
    check_status_change(current, new)


@pytest.mark.parametrize(
    ("current", "new"),
    [(RETIRED, ACTIVE), (RETIRED, IN_SERVICE), (ACTIVE, ACTIVE), (RETIRED, RETIRED)],
)
def test_retired_is_final_and_no_op_changes_are_refused(
    current: VehicleStatus, new: VehicleStatus
) -> None:
    with pytest.raises(InvalidStatusChange):
        check_status_change(current, new)


@pytest.mark.parametrize(
    "written",
    [
        "Dhaka Metro-Ga 12-3456",
        "DHAKA METRO GA 12 3456",
        "  dhaka   metro–ga ১২-৩৪৫৬ ",
        "Dhaka.Metro/Ga-12-3456",
    ],
)
def test_registration_key_treats_spellings_of_one_plate_alike(written: str) -> None:
    assert registration_key(written) == "DHAKA METRO GA 12 3456"


def test_bengali_plates_keep_their_letters() -> None:
    assert registration_key("ঢাকা মেট্রো-গ ১২-৩৪৫৬") == "ঢাকা মেট্রো গ 12 3456"


@pytest.mark.parametrize("blank", ["", "  ", " - "])
def test_blank_registration_is_refused(blank: str) -> None:
    with pytest.raises(InvalidRegistration):
        registration_key(blank)


def test_model_year_bounds() -> None:
    check_model_year(1980, 2026)
    check_model_year(2027, 2026)
    for year in (1979, 2028):
        with pytest.raises(InvalidVehicleData):
            check_model_year(year, 2026)


def test_odometer_never_goes_back() -> None:
    check_odometer(1000, 1000)
    check_odometer(1000, 1500)
    with pytest.raises(InvalidVehicleData):
        check_odometer(1000, 999)


def test_timezone_must_exist() -> None:
    check_timezone("Asia/Dhaka")
    for bad in ("Asia/Dhakka", "", "../etc"):
        with pytest.raises(InvalidVehicleData):
            check_timezone(bad)


def test_unicode_spellings_of_a_bengali_plate_are_one_key() -> None:
    import unicodedata

    plate = "ঢাকা মেট্রো-গ ১২-৩৪৫৬"
    variants = [
        unicodedata.normalize("NFC", plate),
        unicodedata.normalize("NFD", plate),
        plate.replace("ট্রো", "ট্‌রো"),  # zero-width non-joiner
        plate.replace("ট্রো", "ট্‍রো"),  # zero-width joiner
    ]

    assert len({registration_key(v) for v in variants}) == 1
