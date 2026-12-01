import pytest

from renten.shared.money import Money


def test_from_taka_converts_to_paisa() -> None:
    assert Money.from_taka(1250) == Money(125_000)


def test_arithmetic_stays_in_whole_paisa() -> None:
    total = Money(150_050) + Money(49_950) - Money(100)

    assert total == Money(199_900)
    assert -total == Money(-199_900)
    assert Money(2_500) * 3 == 3 * Money(2_500) == Money(7_500)


def test_comparisons_and_predicates() -> None:
    assert Money(1) > Money(0) > Money(-1)
    assert Money.zero().is_zero
    assert Money(-1).is_negative
    assert not Money(0).is_negative


@pytest.mark.parametrize("bad", [12.5, "100", True, None])
def test_paisa_must_be_a_plain_int(bad: object) -> None:
    with pytest.raises(TypeError):
        Money(bad)  # type: ignore[arg-type]


@pytest.mark.parametrize("bad", [1.5, True])
def test_multiplying_by_a_non_int_is_refused(bad: object) -> None:
    with pytest.raises(TypeError):
        Money(100) * bad  # type: ignore[operator]


def test_money_does_not_mix_with_bare_numbers() -> None:
    with pytest.raises(TypeError):
        Money(100) + 5  # type: ignore[operator]
    with pytest.raises(TypeError):
        Money(100) < 5  # type: ignore[operator]  # noqa: B015
