import pytest

from renten.shared.phones import InvalidPhone, normalise_phone


@pytest.mark.parametrize(
    "written",
    [
        "01711223344",
        "01711-223344",
        "+880 1711 223344",
        "008801711223344",
        "০১৭১১২২৩৩৪৪",
    ],
)
def test_bangladeshi_numbers_share_one_form(written: str) -> None:
    assert normalise_phone(written) == "+8801711223344"


def test_foreign_numbers_keep_their_country_code() -> None:
    assert normalise_phone("+44 20 7946 0958") == "+442079460958"


@pytest.mark.parametrize(
    "written", ["", "12345", "01211223344", "+8801211223344", "+12"]
)
def test_invalid_numbers_are_refused_without_echoing_them(written: str) -> None:
    with pytest.raises(InvalidPhone) as error:
        normalise_phone(written)
    assert written.strip() == "" or written not in str(error.value)
