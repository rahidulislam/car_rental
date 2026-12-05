import pytest

from renten.shared.formatting import format_taka, group_lakh
from renten.shared.money import Money


@pytest.mark.parametrize(
    ("whole", "text"),
    [
        (0, "0"),
        (999, "999"),
        (1_000, "1,000"),
        (12_345, "12,345"),
        (1_25_000, "1,25,000"),
        (12_50_000, "12,50,000"),
        (1_00_00_000, "1,00,00,000"),
    ],
)
def test_digits_group_by_lakh_and_crore(whole: int, text: str) -> None:
    assert group_lakh(whole) == text


def test_group_lakh_refuses_negative_numbers() -> None:
    with pytest.raises(ValueError):
        group_lakh(-1)


def test_whole_taka_drop_the_paisa() -> None:
    assert format_taka(Money.from_taka(125_000)) == "৳1,25,000"


def test_paisa_show_with_two_digits() -> None:
    assert format_taka(Money(12_500_005)) == "৳1,25,000.05"


def test_negative_amounts_keep_their_sign() -> None:
    assert format_taka(Money(-5_000_00)) == "-৳5,000"
