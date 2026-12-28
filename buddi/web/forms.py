"""Turns what people type into the models that the rest of the application accepts."""

from collections.abc import Iterable, Mapping
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ValidationError
from pydantic_core import ErrorDetails

from buddi.catalog import ServiceData
from buddi.core.brazil import money, number, read_cents, read_number
from buddi.fields import Cents
from buddi.quotes import ItemData, Quantity

type Problems = dict[str, str]


class Invalid(Exception):
    def __init__(self, problems: Problems) -> None:
        super().__init__(problems)
        self.problems = problems


TypedCents = Annotated[Cents, BeforeValidator(read_cents)]


class ServiceForm(ServiceData):
    unit_price: TypedCents


class ItemForm(ItemData):
    quantity: Annotated[Quantity, BeforeValidator(read_number)]
    unit_price: TypedCents


def read[T: BaseModel](kind: type[T], values: Mapping[str, Any]) -> T:
    """Validates only the text fields that `kind` has, and explains each problem in Portuguese."""
    known = {name: value for name, value in values.items() if name in kind.model_fields}
    try:
        return kind.model_validate(known)
    except ValidationError as error:
        raise Invalid({str(e["loc"][0]): _sentence(e) for e in _first_of_each(error.errors())}) from None


def _first_of_each(errors: Iterable[ErrorDetails]) -> Iterable[ErrorDetails]:
    return {error["loc"]: error for error in reversed(list(errors))}.values()


def _sentence(error: ErrorDetails) -> str:
    field = error["loc"][-1]
    limits = error.get("ctx", {})
    match error["type"]:
        case "missing":
            return "Preencha este campo."
        case "string_too_short" | "too_short":
            least = limits["min_length"]
            return "Preencha este campo." if least == 1 else f"Use ao menos {least} caracteres."
        case "string_too_long" | "too_long":
            return f"Use no máximo {limits['max_length']} caracteres."
        case "value_error" if not str(error["input"]).strip():
            return "Preencha este campo."
        case "value_error" if field == "email":
            return "Escreva um e-mail válido."
        case "value_error":
            return "Escreva um número, como 12,50."
        case "int_parsing" | "int_from_float":
            return "Escreva um número inteiro."
        case "greater_than" | "greater_than_equal":
            return "Use um número maior que zero."
        case "less_than_equal":
            most = limits["le"]
            return f"O máximo é {money(most) if field == 'unit_price' else number(most)}."
        case _:
            return "Confira este campo."
