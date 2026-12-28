from datetime import UTC, datetime
from decimal import Decimal

import pytest

from buddi.core import brazil


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("80", "80"),
        ("12,5", "12.5"),
        ("12.5", "12.5"),
        ("1.234", "1234"),
        ("1.234,56", "1234.56"),
        ("1.234.567", "1234567"),
        (" 0,50 ", "0.50"),
        ("R$ 30,00", "30.00"),
        ("R$\u00a01.234,56", "1234.56"),
    ],
)
def test_reads_numbers_as_brazilians_write_them(text: str, number: str) -> None:
    assert brazil.read_number(text) == Decimal(number)


@pytest.mark.parametrize(
    "text", ["", "abc", "-1", "1,2,3", "1.23.4", "12.3456", "1e5", "NaN", "1,234.56", "٣", "1.2345,00"]
)
def test_refuses_what_could_be_read_in_two_ways(text: str) -> None:
    with pytest.raises(ValueError, match="number"):
        brazil.read_number(text)


def test_cents_have_two_places() -> None:
    assert brazil.read_cents("19,9") == 1990
    with pytest.raises(ValueError, match="number"):
        brazil.read_cents("19,999")


@pytest.mark.parametrize("cents", [0, 5, 1990, 123456, 100_000_000])
def test_what_is_shown_can_be_typed_back(cents: int) -> None:
    assert brazil.read_cents(brazil.money(cents)) == cents


def test_shows_numbers() -> None:
    assert brazil.money(12345678) == "R$\u00a0123.456,78"
    assert [brazil.number(Decimal(n)) for n in ("80.00", "12.50", "1000.25", "10")] == [
        "80",
        "12,5",
        "1.000,25",
        "10",
    ]


def test_dates_are_in_brasilia() -> None:
    at = datetime(2027, 1, 8, 2, 59, tzinfo=UTC)

    assert brazil.day(at) == "07/01/2027"
    assert brazil.moment(at) == "07/01/2027, 23:59"


@pytest.mark.parametrize(
    ("typed", "digits"),
    [
        ("(48) 99999-0000", "5548999990000"),
        ("48 3333-0000", "554833330000"),
        ("+55 48 99999-0000", "5548999990000"),
        ("99999-0000", None),
        ("", None),
    ],
)
def test_phone_for_whatsapp(typed: str, digits: str | None) -> None:
    assert brazil.whatsapp_number(typed) == digits
