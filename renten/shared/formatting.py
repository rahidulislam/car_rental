"""Showing money the way Bangladeshi customers and staff read it.

Pure Python: no Django imports (import-linter).
"""

from __future__ import annotations

from renten.shared.money import PAISA_PER_TAKA, Money

TAKA_SIGN = "৳"


def group_lakh(whole: int) -> str:
    """Group digits the South Asian way: ``1250000`` -> ``12,50,000``."""
    if whole < 0:
        raise ValueError("group_lakh takes a non-negative number")
    digits = str(whole)
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    pairs: list[str] = []
    while len(head) > 2:
        head, pair = head[:-2], head[-2:]
        pairs.insert(0, pair)
    return ",".join([head, *pairs, tail])


def format_taka(amount: Money) -> str:
    """``Money(12_500_050)`` -> ``"৳1,25,000.50"``; whole taka drop the
    paisa: ``"৳1,25,000"``."""
    sign = "-" if amount.is_negative else ""
    whole, paisa = divmod(abs(amount.paisa), PAISA_PER_TAKA)
    text = f"{sign}{TAKA_SIGN}{group_lakh(whole)}"
    return f"{text}.{paisa:02d}" if paisa else text
