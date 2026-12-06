"""Read-only lookups for the accounts context."""

from __future__ import annotations

from renten.rental.accounts.models import User
from renten.shared.phones import InvalidPhone, normalise_phone


def find_user(login: str) -> User | None:
    """The account a phone number or email belongs to, or ``None``."""
    login = login.strip()
    if not login:
        return None
    if "@" in login:
        return User.objects.filter(email__iexact=login).first()
    try:
        phone = normalise_phone(login)
    except InvalidPhone:
        return None
    return User.objects.filter(phone=phone).first()
