"""Signed links that let a customer open their own booking without an
account (guest checkout). The token names the booking's public ID; nobody
can make one without ``SECRET_KEY``, so a booking reference alone opens
nothing."""

from __future__ import annotations

from uuid import UUID

from django.core import signing

from renten.shared.errors import NotFound

_SALT = "renten.bookings.view"


def booking_token(booking_id: UUID) -> str:
    return signing.dumps(str(booking_id), salt=_SALT, compress=True)


def booking_id_from_token(token: str) -> UUID:
    """Raises ``NotFound`` for a token that was not made here."""
    try:
        return UUID(signing.loads(token, salt=_SALT))
    except signing.BadSignature, ValueError:
        raise NotFound("no booking for this link") from None
