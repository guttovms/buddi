"""Checks by code what a model says that it found in someone's speech."""

import re
from collections.abc import Collection
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from buddi.core.brazil import read_number


class Doubt(StrEnum):
    NOT_SAID = "not_said"
    UNKNOWN_SERVICE = "unknown_service"
    NOT_IN_CATALOG = "not_in_catalog"
    NO_QUANTITY = "no_quantity"
    OTHER_QUANTITY = "other_quantity"


@dataclass(frozen=True, slots=True)
class Claim:
    service: str | None
    quantity: Decimal | None
    quote: str


def check(speech: str, services: Collection[str], claim: Claim) -> Doubt | None:
    """Tells why an item cannot enter the quote by itself. It does not understand meaning."""
    quote = _plain(claim.quote)
    if not quote or quote not in _plain(speech):
        return Doubt.NOT_SAID
    if claim.service is not None and claim.service not in services:
        return Doubt.UNKNOWN_SERVICE
    if claim.quantity is not None and claim.quantity not in numbers_in(claim.quote):
        return Doubt.OTHER_QUANTITY
    if claim.service is None:
        return Doubt.NOT_IN_CATALOG
    if claim.quantity is None:
        return Doubt.NO_QUANTITY
    return None


def _plain(text: str) -> str:
    return " ".join(text.casefold().split())


_SMALL = {
    word: value
    for value, words in enumerate(
        (
            "zero",
            "um uma",
            "dois duas",
            "três tres",
            "quatro",
            "cinco",
            "seis",
            "sete",
            "oito",
            "nove",
            "dez",
            "onze",
            "doze",
            "treze",
            "quatorze catorze",
            "quinze",
            "dezesseis",
            "dezessete",
            "dezoito",
            "dezenove",
        )
    )
    for word in words.split()
}
_TENS = {
    word: value * 10
    for value, word in enumerate(
        ("vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa"), start=2
    )
}
_HUNDREDS = {"cem": 100, "cento": 100} | {
    word: value * 100
    for value, words in enumerate(
        (
            "duzentos duzentas",
            "trezentos trezentas",
            "quatrocentos quatrocentas",
            "quinhentos quinhentas",
            "seiscentos seiscentas",
            "setecentos setecentas",
            "oitocentos oitocentas",
            "novecentos novecentas",
        ),
        start=2,
    )
    for word in words.split()
}
_WORDS = _SMALL | _TENS | _HUNDREDS
_HALF = Decimal("0.5")
_TOKEN = re.compile(r"\d+(?:[.,]\d+)*|[^\W\d_]+|[^\w\s]")


def numbers_in(text: str) -> set[Decimal]:
    """Finds numbers in digits or in words, such as `12,5`, `doze e meio` and `meia dúzia`."""
    tokens = _TOKEN.findall(text.casefold())
    found: set[Decimal] = set()
    at = 0
    while at < len(tokens):
        value, end = _number(tokens, at)
        if value is None:
            at += 1
            continue
        found.add(value)
        # "três diárias e meia": the unit comes between the number and the half.
        if tokens[end + 1 : end + 3] in (["e", "meia"], ["e", "meio"]):
            found.add(value + _HALF)
            end += 3
        at = end
    return found


def _number(tokens: list[str], at: int) -> tuple[Decimal | None, int]:
    if tokens[at] == "meia" and tokens[at + 1 : at + 2] == ["dúzia"]:
        return Decimal(6), at + 2
    if tokens[at] == "meia":
        return _HALF, at + 1
    value, end = _whole(tokens, at)
    if value is None:
        return None, at
    if tokens[end : end + 1] == ["vírgula"]:
        decimals, after = _whole(tokens, end + 1)
        if decimals is not None and decimals < 100:
            return value + decimals / (10 if decimals < 10 else 100), after
    if tokens[end : end + 2] in (["e", "meio"], ["e", "meia"]):
        return value + _HALF, end + 2
    if tokens[end : end + 1] in (["dúzia"], ["dúzias"]):
        half = tokens[end + 1 : end + 3] == ["e", "meia"]
        return value * 12 + (6 if half else 0), end + (3 if half else 1)
    return value, end


def _whole(tokens: list[str], at: int) -> tuple[Decimal | None, int]:
    if at < len(tokens) and tokens[at][0].isdecimal():
        try:
            value = read_number(tokens[at])
        except ValueError:
            return None, at
        return (value * 1000, at + 2) if tokens[at + 1 : at + 2] == ["mil"] else (value, at + 1)
    thousands, end = _below_thousand(tokens, at)
    if tokens[end : end + 1] != ["mil"]:
        return (Decimal(thousands), end) if end > at else (None, at)
    total = (thousands or 1) * 1000
    end += 1
    rest, after = _below_thousand(tokens, end + (tokens[end : end + 1] == ["e"]))
    return (Decimal(total + rest), after) if rest else (Decimal(total), end)


def _below_thousand(tokens: list[str], at: int) -> tuple[int, int]:
    """Adds hundreds, tens and units, which must come in this order to be the same number."""
    total, end, limit = 0, at, 1000
    while True:
        step = end + (end > at and tokens[end : end + 1] == ["e"])
        value = _WORDS.get(tokens[step]) if step < len(tokens) else None
        if value is None or value >= limit:
            return total, end
        total += value
        end = step + 1
        limit = 100 if value >= 100 else 10 if value >= 20 else 0
