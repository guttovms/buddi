"""Fills the database with a fictional business."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from buddi import accounts, catalog, quotes
from buddi.accounts import BusinessData, EmailTaken, NewAccount
from buddi.catalog import CustomerData, ServiceData
from buddi.core.status import Status
from buddi.db import migrate
from buddi.quotes import ItemData, QuoteData
from buddi.settings import Settings

EMAIL = "demo@example.com"
PASSWORD = "demonstracao"  # noqa: S105

SERVICES = {
    "Pintura de parede": ("m²", 2800, "Duas demãos de tinta acrílica."),
    "Pintura de teto": ("m²", 3200, "Tinta fosca branca."),
    "Massa corrida": ("m²", 1950, "Aplicação e lixamento."),
    "Pintura de porta": ("un.", 18000, "Esmalte dos dois lados."),
    "Pintura de portão": ("m²", 6500, "Inclui fundo antiferrugem."),
    "Proteção de piso e móveis": ("serviço", 15000, ""),
}
CUSTOMERS = {
    "Rafael Lima": "(48) 90000-0001",
    "Beatriz Souza": "(48) 90000-0002",
    "Mercado Exemplo": "(48) 90000-0003",
    "Joana Prado": "(48) 90000-0004",
    "Condomínio Exemplo": "(48) 90000-0005",
}
QUOTES: list[tuple[str, int, int, str | None, list[tuple[str, str]]]] = [
    (
        "Condomínio Exemplo",
        40,
        15,
        "expire",
        [("Pintura de portão", "24"), ("Proteção de piso e móveis", "1")],
    ),
    ("Joana Prado", 20, 30, "decline", [("Pintura de teto", "38.5")]),
    ("Mercado Exemplo", 9, 30, "approve", [("Pintura de parede", "210"), ("Massa corrida", "60")]),
    ("Beatriz Souza", 3, 15, "send", [("Pintura de porta", "4"), ("Pintura de parede", "46")]),
    (
        "Rafael Lima",
        1,
        10,
        "send",
        [("Pintura de parede", "80"), ("Massa corrida", "12.5"), ("Proteção de piso e móveis", "1")],
    ),
    ("Joana Prado", 0, 30, None, [("Pintura de parede", "32")]),
]


def fill(db: Session, now: datetime) -> None:
    data = NewAccount(email=EMAIL, password=SecretStr(PASSWORD), business_name="Silva Pinturas")
    account_id = accounts.sign_up(db, data, now).id
    accounts.change_business(
        db,
        account_id,
        BusinessData(business_name="Silva Pinturas", phone="(48) 90000-0000", city="Cidade Exemplo"),
    )
    for name, (unit, unit_price, description) in SERVICES.items():
        service = ServiceData(name=name, unit=unit, unit_price=unit_price, description=description)
        catalog.add_service(db, account_id, service)
    customers = {
        name: catalog.add_customer(db, account_id, CustomerData(name=name, phone=phone)).id
        for name, phone in CUSTOMERS.items()
    }
    for customer, days_ago, valid_days, action, lines in QUOTES:
        items = [
            ItemData(
                name=name,
                description=SERVICES[name][2],
                unit=SERVICES[name][0],
                unit_price=SERVICES[name][1],
                quantity=Decimal(quantity),
            )
            for name, quantity in lines
        ]
        content = QuoteData(
            customer_id=customers[customer],
            items=items,
            valid_days=valid_days,
            payment_terms="Metade para começar e metade na entrega.",
            notes="Tinta por conta do cliente.",
        )
        at = now - timedelta(days=days_ago)
        quote = quotes.create(db, account_id, content, at)
        if action is None:
            continue
        quotes.send(db, account_id, quote.id, at + timedelta(minutes=8))
        if action in ("approve", "decline") and quote.link_code:
            answered = at + timedelta(hours=5)
            quotes.answer(db, quote.link_code, version=1, approve=action == "approve", now=answered)
        if customer == "Rafael Lima":
            quotes.revise(db, account_id, quote.id, Status.SENT, at + timedelta(hours=1))
            cheaper = content.model_copy(update={"items": items[:2]})
            quotes.edit(db, account_id, quote.id, cheaper)
            quotes.send(db, account_id, quote.id, at + timedelta(hours=2))


def main() -> None:
    settings = Settings()  # type: ignore[call-arg]
    engine = create_engine(settings.database_url)
    migrate(engine)
    try:
        with sessionmaker(engine).begin() as db:
            fill(db, datetime.now(UTC))
    except EmailTaken:
        print("The demonstration account already exists.")
    print(f"Log in at {settings.public_url}/entrar with {EMAIL} and {PASSWORD}")


if __name__ == "__main__":
    main()
