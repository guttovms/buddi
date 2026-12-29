"""Turns a speech into items for a person to review. The part that is in doubt stays empty."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from ditou.core.speech import Doubt
from ditou.llm import Llm
from ditou.models import Service
from ditou.reading import Finding, Offer, read_speech

CHECKED_QUANTITY = {None, Doubt.NOT_IN_CATALOG}


@dataclass(frozen=True, slots=True)
class Suggestion:
    name: str
    description: str
    unit: str
    unit_price: int | None
    quantity: Decimal | None
    quote: str
    doubt: Doubt | None


def suggest(llm: Llm, speech: str, services: Sequence[Service]) -> list[Suggestion]:
    catalog = {f"S{number}": service for number, service in enumerate(services, 1)}
    offers = {code: Offer(each.name, each.unit, each.description) for code, each in catalog.items()}
    return [
        _suggestion(finding, catalog.get(finding.claim.service or ""))
        for finding in read_speech(llm, speech, offers)
    ]


def _suggestion(finding: Finding, service: Service | None) -> Suggestion:
    claim, doubt = finding.claim, finding.doubt
    said = claim.quote.strip()
    return Suggestion(
        name=service.name if service else said[:1].upper() + said[1:120],
        description=service.description if service else "",
        unit=service.unit if service else "",
        unit_price=service.unit_price if service else None,
        quantity=claim.quantity if doubt in CHECKED_QUANTITY else None,
        quote=claim.quote,
        doubt=doubt,
    )


def around(speech: str, quote: str) -> tuple[str, str, str] | None:
    """Splits the speech at the quote, which can differ in capital letters and spaces."""
    words = quote.split()
    found = re.search(r"\s+".join(map(re.escape, words)), speech, re.IGNORECASE) if words else None
    if found is None:
        return None
    return speech[: found.start()], found[0], speech[found.end() :]
