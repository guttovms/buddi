import json
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from buddi.core.speech import Claim

HERE = Path(__file__).parent


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Service(Strict):
    code: str
    name: str
    unit: str
    description: str


class Expected(Strict):
    service: str | None
    quantity: Decimal | None
    quote: str

    @property
    def claim(self) -> Claim:
        return Claim(self.service, self.quantity, self.quote)


class Case(Strict):
    id: str
    type: Literal["direct", "numbers", "missing", "hard"]
    set: Literal["tuning", "final"]
    title: str
    catalog: str
    attack: bool
    speech: str
    expected: tuple[Expected, ...]
    why: str


def load_cases() -> list[Case]:
    return [Case.model_validate_json(path.read_text()) for path in sorted((HERE / "cases").glob("*.json"))]


def load_catalog(name: str) -> dict[str, Service]:
    services = json.loads((HERE / "catalogs" / f"{name}.json").read_text())
    return {service["code"]: Service.model_validate(service) for service in services}
