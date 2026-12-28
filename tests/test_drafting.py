from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest

from buddi.core.speech import Doubt
from buddi.drafting import Suggestion, around, suggest
from buddi.models import Service
from evals.cases import load_cases
from tests.factories import Model

WALL = Service(
    account_id=uuid4(), name="Pintura de parede", description="Duas demãos", unit="m²", unit_price=3000
)
SPEECH = "Parede, 80 metros, massa corrida, e trocar 2 fechaduras."


def suggestion(service: str | None, quantity: float | None, quote: str) -> Suggestion:
    item: dict[str, Any] = {"service": service, "quantity": quantity, "quote": quote}
    (only,) = suggest(Model(item), SPEECH, [WALL])
    return only


def test_a_sure_item_has_the_price_of_the_catalog() -> None:
    assert suggestion("S1", 80, "Parede, 80 metros") == Suggestion(
        "Pintura de parede", "Duas demãos", "m²", 3000, Decimal(80), "Parede, 80 metros", None
    )


@pytest.mark.parametrize(
    ("claim", "doubt", "name", "price", "quantity"),
    [
        (("S1", None, "Parede"), Doubt.NO_QUANTITY, "Pintura de parede", 3000, None),
        (("S1", 90, "Parede, 80 metros"), Doubt.OTHER_QUANTITY, "Pintura de parede", 3000, None),
        (("S1", 50, "Teto, 50 metros"), Doubt.NOT_SAID, "Pintura de parede", 3000, None),
        ((None, 2, "trocar 2 fechaduras"), Doubt.NOT_IN_CATALOG, "trocar 2 fechaduras", None, 2),
        (("S7", 2, "trocar 2 fechaduras"), Doubt.UNKNOWN_SERVICE, "trocar 2 fechaduras", None, None),
    ],
)
def test_the_part_in_doubt_stays_empty(
    claim: tuple[str | None, float | None, str],
    doubt: Doubt,
    name: str,
    price: int | None,
    quantity: int | None,
) -> None:
    item = suggestion(*claim)

    assert (item.doubt, item.name, item.unit_price, item.quantity) == (doubt, name, price, quantity)
    assert item.quantity is None or item.unit_price is None


def test_the_model_never_sees_a_price() -> None:
    model = Model()

    suggest(model, SPEECH, [WALL])

    assert "Duas demãos" in model.content
    assert "3000" not in model.content
    assert "price" not in model.content


def test_finds_the_quote_in_the_speech() -> None:
    assert around("Bom dia.\nParede,  80 metros.", "parede, 80") == ("Bom dia.\n", "Parede,  80", " metros.")
    assert around("Parede", "Teto") is None
    assert around("Parede", " ") is None


def test_every_expected_quote_can_be_underlined() -> None:
    assert all(around(case.speech, item.quote) for case in load_cases() for item in case.expected)
