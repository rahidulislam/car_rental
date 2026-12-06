"""What the customer site shows about the rental company."""

from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings


@dataclass(frozen=True, slots=True)
class Company:
    """What the site shows about the rental company. Empty values are
    left off the page, never filled with made-up details."""

    name: str
    phone: str
    address: str

    @property
    def phone_link(self) -> str:
        return "tel:" + "".join(c for c in self.phone if c.isdigit() or c == "+")


def company() -> Company:
    return Company(
        name=settings.RENTEN_COMPANY_NAME,
        phone=settings.RENTEN_COMPANY_PHONE,
        address=settings.RENTEN_COMPANY_ADDRESS,
    )
