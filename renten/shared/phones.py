"""Phone numbers in one canonical form. Pure Python: no Django imports.

Customers and user accounts both key on the E.164 form, so ``01711-223344``,
``+880 1711 223344`` and Bengali digits all match the same person. Messages
never contain the number itself: they reach logs.
"""

from __future__ import annotations

import re

from renten.shared.errors import DomainError


class InvalidPhone(DomainError):
    pass


_BENGALI_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_BD_MOBILE = re.compile(r"^01[3-9]\d{8}$")
_INTERNATIONAL = re.compile(r"^\d{8,15}$")  # E.164 without the plus


def normalise_phone(raw: str) -> str:
    """E.164 form: ``01711-223344``, ``+880 1711 223344`` and Bengali digits
    all give ``+8801711223344``. Foreign numbers must start with ``+`` or
    ``00`` and are kept as given."""
    text = raw.translate(_BENGALI_DIGITS).strip()
    international = text.startswith(("+", "00"))
    digits = re.sub(r"\D", "", text)
    if international:
        digits = digits.removeprefix("00") if text.startswith("00") else digits
        if digits.startswith("880"):
            national = "0" + digits[3:]
            if not _BD_MOBILE.match(national):
                raise InvalidPhone("not a Bangladeshi mobile number")
            return "+88" + national
        if not _INTERNATIONAL.match(digits):
            raise InvalidPhone("not a valid international number")
        return "+" + digits
    if digits.startswith("880"):
        digits = "0" + digits[3:]
    if not _BD_MOBILE.match(digits):
        raise InvalidPhone("not a Bangladeshi mobile number")
    return "+88" + digits
