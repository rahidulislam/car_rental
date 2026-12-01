"""Money as an integer number of paisa (1 taka = 100 paisa).

Never a float and never a ``Decimal`` amount of taka. ``Money`` offers no
operation that rounds: rules that divide money (VAT, percentage coupons)
decide their own rounding where the rule lives.
"""

from __future__ import annotations

from dataclasses import dataclass

PAISA_PER_TAKA = 100


def _require_int(value: object, name: str) -> int:
    # bool is a subclass of int; True paisa is always a bug.
    if type(value) is not int:
        raise TypeError(f"{name} must be int, got {type(value).__name__}")
    return value


@dataclass(frozen=True, slots=True, order=True)
class Money:
    """An amount in Bangladeshi taka, stored as whole paisa. May be negative."""

    paisa: int

    def __post_init__(self) -> None:
        _require_int(self.paisa, "paisa")

    @classmethod
    def zero(cls) -> Money:
        return cls(0)

    @classmethod
    def from_taka(cls, taka: int) -> Money:
        return cls(_require_int(taka, "taka") * PAISA_PER_TAKA)

    def __add__(self, other: Money) -> Money:
        if not isinstance(other, Money):
            return NotImplemented
        return Money(self.paisa + other.paisa)

    def __sub__(self, other: Money) -> Money:
        if not isinstance(other, Money):
            return NotImplemented
        return Money(self.paisa - other.paisa)

    def __neg__(self) -> Money:
        return Money(-self.paisa)

    def __mul__(self, factor: int) -> Money:
        return Money(self.paisa * _require_int(factor, "factor"))

    __rmul__ = __mul__

    @property
    def is_zero(self) -> bool:
        return self.paisa == 0

    @property
    def is_negative(self) -> bool:
        return self.paisa < 0
