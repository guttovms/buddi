from decimal import Decimal

import pytest

from buddi.core.money import line_total


@pytest.mark.parametrize(
    ("quantity", "unit_price", "total"),
    [
        ("1", 3000, 3000),
        ("80", 3000, 240000),
        ("12.50", 1999, 24988),
        ("0.50", 1, 1),
        ("0.49", 1, 0),
        ("3", 0, 0),
    ],
)
def test_line_total_rounds_half_a_cent_up(quantity: str, unit_price: int, total: int) -> None:
    assert line_total(Decimal(quantity), unit_price) == total
