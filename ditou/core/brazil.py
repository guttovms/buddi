"""Numbers, dates and phones the way Brazilians write them."""

import re
from datetime import datetime
from decimal import Decimal

from ditou.core.status import BRASILIA

_THOUSANDS = re.compile(r"[0-9]{1,3}(\.[0-9]{3})+(,[0-9]+)?")
_PLAIN = re.compile(r"[0-9]+([.,][0-9]{1,2})?")


def read_number(text: str) -> Decimal:
    """Reads `1.234` as one thousand two hundred and thirty-four, and `12.5` as twelve and a half."""
    text = text.replace("R$", "").strip()
    if _THOUSANDS.fullmatch(text):
        return Decimal(text.replace(".", "").replace(",", "."))
    if _PLAIN.fullmatch(text):
        return Decimal(text.replace(",", "."))
    raise ValueError("not a number")


def read_cents(text: str) -> int:
    cents = read_number(text) * 100
    if cents != int(cents):
        raise ValueError("not a number of cents")
    return int(cents)


def money(cents: int) -> str:
    return f"R$\u00a0{_swap(f'{Decimal(cents) / 100:,.2f}')}"


def number(value: Decimal) -> str:
    text = f"{value:,.2f}"
    return _swap(text.rstrip("0").rstrip("."))


def day(at: datetime) -> str:
    return f"{at.astimezone(BRASILIA):%d/%m/%Y}"


def moment(at: datetime) -> str:
    return f"{at.astimezone(BRASILIA):%d/%m/%Y, %H:%M}"


def whatsapp_number(phone: str) -> str | None:
    digits = re.sub(r"[^0-9]", "", phone)
    if len(digits) in (10, 11):
        return f"55{digits}"
    if len(digits) in (12, 13) and digits.startswith("55"):
        return digits
    return None


def _swap(text: str) -> str:
    return text.translate(str.maketrans(",.", ".,"))
