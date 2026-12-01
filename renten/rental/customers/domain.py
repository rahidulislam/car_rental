"""Customer and KYC rules. Pure Python: no Django imports (import-linter).

Messages raised from here never contain a name, phone number or document
detail: they reach logs, and logs are not erased with the customer.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from renten.shared.errors import DomainError


class InvalidCustomerData(DomainError):
    pass


# --- phone numbers ------------------------------------------------------------

_BENGALI_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_BD_MOBILE = re.compile(r"^01[3-9]\d{8}$")
_INTERNATIONAL = re.compile(r"^\d{8,15}$")  # E.164 without the plus


def phone_key(raw: str) -> str:
    """E.164 form used as the unique key: ``01711-223344``, ``+880 1711
    223344`` and Bengali digits all give ``+8801711223344``. Foreign numbers
    must start with ``+`` or ``00`` and are kept as given."""
    text = raw.translate(_BENGALI_DIGITS).strip()
    international = text.startswith(("+", "00"))
    digits = re.sub(r"\D", "", text)
    if international:
        digits = digits.removeprefix("00") if text.startswith("00") else digits
        if digits.startswith("880"):
            national = "0" + digits[3:]
            if not _BD_MOBILE.match(national):
                raise InvalidCustomerData("not a Bangladeshi mobile number")
            return "+88" + national
        if not _INTERNATIONAL.match(digits):
            raise InvalidCustomerData("not a valid international number")
        return "+" + digits
    if digits.startswith("880"):
        digits = "0" + digits[3:]
    if not _BD_MOBILE.match(digits):
        raise InvalidCustomerData("not a Bangladeshi mobile number")
    return "+88" + digits


# --- documents and review -----------------------------------------------------


class DocumentKind(StrEnum):
    NID = "NID"
    PASSPORT = "PASSPORT"
    LICENCE = "LICENCE"


IDENTITY_KINDS = frozenset({DocumentKind.NID, DocumentKind.PASSPORT})
NEEDS_EXPIRY = frozenset({DocumentKind.PASSPORT, DocumentKind.LICENCE})


class DocumentStatus(StrEnum):
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"


class KycStatus(StrEnum):
    MISSING = "MISSING"
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class InvalidReview(DomainError):
    pass


def check_review(
    kind: DocumentKind,
    current: DocumentStatus,
    decision: DocumentStatus,
    expires_on: date | None,
    today: date,
) -> None:
    """A document is reviewed once; a correction is a new upload.
    Passports and licences need an expiry date in the future to be verified."""
    if current is not DocumentStatus.PENDING:
        raise InvalidReview("this document has already been reviewed")
    if decision is DocumentStatus.PENDING:
        raise InvalidReview("a review must verify or reject")
    if decision is DocumentStatus.VERIFIED and kind in NEEDS_EXPIRY:
        if expires_on is None:
            raise InvalidReview(f"a {kind.lower()} needs its expiry date")
        if expires_on <= today:
            raise InvalidReview(f"this {kind.lower()} has expired")


@dataclass(frozen=True, slots=True)
class DocumentFacts:
    kind: DocumentKind
    status: DocumentStatus
    uploaded_at: datetime
    expires_on: date | None = None


def kyc_status(
    documents: Iterable[DocumentFacts], kinds: frozenset[DocumentKind], on: date
) -> KycStatus:
    """Status of one requirement (identity or licence) on date ``on``.

    Any verified document valid on ``on`` satisfies it, even if a newer one
    was rejected (a bad re-upload does not undo a good one). Otherwise the
    newest relevant document decides; a verified one past its expiry date
    counts as EXPIRED. A document is valid up to and including its expiry
    date.
    """
    relevant = sorted(
        (d for d in documents if d.kind in kinds),
        key=lambda d: d.uploaded_at,
        reverse=True,
    )
    if not relevant:
        return KycStatus.MISSING
    if any(
        d.status is DocumentStatus.VERIFIED
        and (d.expires_on is None or d.expires_on >= on)
        for d in relevant
    ):
        return KycStatus.VERIFIED
    newest = relevant[0]
    if newest.status is DocumentStatus.VERIFIED:
        return KycStatus.EXPIRED
    return KycStatus(newest.status.value)


class CustomerNotReady(DomainError):
    def __init__(self, reasons: tuple[str, ...]) -> None:
        super().__init__("customer cannot pick up: " + ", ".join(reasons))
        self.reasons = reasons


def check_ready_for_pickup(
    documents: Iterable[DocumentFacts],
    *,
    blacklisted: bool,
    pickup_on: date,
    needs_licence: bool,
) -> None:
    """Raise unless identity (and, for self-drive, the licence) is verified
    and valid on the pickup date and the customer is not blacklisted."""
    docs = tuple(documents)
    reasons: list[str] = []
    if blacklisted:
        reasons.append("blacklisted")
    identity = kyc_status(docs, IDENTITY_KINDS, pickup_on)
    if identity is not KycStatus.VERIFIED:
        reasons.append(f"identity {identity.lower()}")
    if needs_licence:
        licence = kyc_status(docs, frozenset({DocumentKind.LICENCE}), pickup_on)
        if licence is not KycStatus.VERIFIED:
            reasons.append(f"licence {licence.lower()}")
    if reasons:
        raise CustomerNotReady(tuple(reasons))
