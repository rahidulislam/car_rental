from datetime import UTC, date, datetime

import pytest

from renten.rental.customers.domain import (
    IDENTITY_KINDS,
    CustomerNotReady,
    DocumentFacts,
    DocumentKind,
    DocumentStatus,
    InvalidCustomerData,
    InvalidReview,
    KycStatus,
    check_ready_for_pickup,
    check_review,
    kyc_status,
    phone_key,
)

NID, PASSPORT, LICENCE = DocumentKind
PENDING, VERIFIED, REJECTED = DocumentStatus
TODAY = date(2026, 12, 1)
LICENCE_ONLY = frozenset({LICENCE})


def doc(
    kind: DocumentKind,
    status: DocumentStatus,
    day: int = 1,
    expires_on: date | None = None,
) -> DocumentFacts:
    return DocumentFacts(kind, status, datetime(2026, 11, day, tzinfo=UTC), expires_on)


# --- phone ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "written",
    [
        "01711223344",
        "01711-223344",
        "+880 1711 223344",
        "8801711223344",
        "008801711223344",
        "০১৭১১২২৩৩৪৪",
        " (+880) 1711-22-33-44 ",
    ],
)
def test_one_bangladeshi_mobile_has_one_key(written: str) -> None:
    assert phone_key(written) == "+8801711223344"


def test_foreign_numbers_are_kept_in_international_form() -> None:
    assert phone_key("+44 20 7946 0958") == "+442079460958"
    assert phone_key("0044 20 7946 0958") == "+442079460958"


@pytest.mark.parametrize(
    "bad", ["", "12345", "01211223344", "0171122334", "+880 2 9876543", "+12"]
)
def test_invalid_numbers_are_refused(bad: str) -> None:
    with pytest.raises(InvalidCustomerData):
        phone_key(bad)


def test_phone_errors_do_not_echo_the_number() -> None:
    with pytest.raises(InvalidCustomerData) as error:
        phone_key("01211223344")

    assert "0121" not in str(error.value)


# --- review --------------------------------------------------------------------


def test_nid_is_verified_without_an_expiry() -> None:
    check_review(NID, PENDING, VERIFIED, None, TODAY)


@pytest.mark.parametrize("kind", [PASSPORT, LICENCE])
def test_passports_and_licences_need_a_future_expiry(kind: DocumentKind) -> None:
    check_review(kind, PENDING, VERIFIED, date(2027, 1, 1), TODAY)
    for expires_on in (None, TODAY):
        with pytest.raises(InvalidReview):
            check_review(kind, PENDING, VERIFIED, expires_on, TODAY)


def test_rejecting_needs_no_expiry() -> None:
    check_review(LICENCE, PENDING, REJECTED, None, TODAY)


@pytest.mark.parametrize("current", [VERIFIED, REJECTED])
def test_a_document_is_reviewed_once(current: DocumentStatus) -> None:
    with pytest.raises(InvalidReview):
        check_review(NID, current, VERIFIED, None, TODAY)


def test_a_review_must_decide() -> None:
    with pytest.raises(InvalidReview):
        check_review(NID, PENDING, PENDING, None, TODAY)


# --- status --------------------------------------------------------------------


def test_status_without_documents_is_missing() -> None:
    assert kyc_status([doc(LICENCE, VERIFIED)], IDENTITY_KINDS, TODAY) is (
        KycStatus.MISSING
    )


def test_passport_satisfies_identity() -> None:
    passport = doc(PASSPORT, VERIFIED, expires_on=date(2030, 1, 1))

    assert kyc_status([passport], IDENTITY_KINDS, TODAY) is KycStatus.VERIFIED


def test_a_newer_rejection_does_not_undo_a_verified_document() -> None:
    docs = [doc(NID, VERIFIED, day=1), doc(NID, REJECTED, day=5)]

    assert kyc_status(docs, IDENTITY_KINDS, TODAY) is KycStatus.VERIFIED


def test_otherwise_the_newest_document_decides() -> None:
    assert (
        kyc_status(
            [doc(NID, REJECTED, day=1), doc(NID, PENDING, day=5)], IDENTITY_KINDS, TODAY
        )
        is KycStatus.PENDING
    )
    assert (
        kyc_status(
            [doc(NID, PENDING, day=1), doc(NID, REJECTED, day=5)], IDENTITY_KINDS, TODAY
        )
        is KycStatus.REJECTED
    )


def test_expiry_is_judged_on_the_given_date_inclusive() -> None:
    licence = [doc(LICENCE, VERIFIED, expires_on=date(2026, 12, 10))]

    assert kyc_status(licence, LICENCE_ONLY, date(2026, 12, 10)) is KycStatus.VERIFIED
    assert kyc_status(licence, LICENCE_ONLY, date(2026, 12, 11)) is KycStatus.EXPIRED


# --- pickup readiness ------------------------------------------------------------


GOOD = [doc(NID, VERIFIED), doc(LICENCE, VERIFIED, expires_on=date(2027, 6, 1))]


def test_verified_customer_may_pick_up() -> None:
    check_ready_for_pickup(GOOD, blacklisted=False, pickup_on=TODAY, needs_licence=True)


def test_chauffeur_rentals_need_no_licence() -> None:
    check_ready_for_pickup(
        [doc(NID, VERIFIED)], blacklisted=False, pickup_on=TODAY, needs_licence=False
    )


def test_every_reason_is_reported() -> None:
    with pytest.raises(CustomerNotReady) as not_ready:
        check_ready_for_pickup(
            [doc(LICENCE, VERIFIED, expires_on=date(2026, 12, 5))],
            blacklisted=True,
            pickup_on=date(2026, 12, 6),
            needs_licence=True,
        )

    assert not_ready.value.reasons == (
        "blacklisted",
        "identity missing",
        "licence expired",
    )
