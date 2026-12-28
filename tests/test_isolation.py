"""Bruno tries every operation on what belongs to Ana."""

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from types import ModuleType
from uuid import UUID

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from buddi import accounts, catalog, quotes
from buddi.catalog import CustomerData, ServiceData
from buddi.core.status import Status
from buddi.errors import NotFound
from buddi.models import Base
from buddi.quotes import ItemData, QuoteData
from tests.factories import new_account

NOW = datetime(2026, 12, 28, 15, 0, tzinfo=UTC)
SERVICE = ServiceData(name="Pintura", unit="m²", unit_price=3000)
CUSTOMER = CustomerData(name="Rafael")
ITEM = ItemData(name="Pintura", unit="m²", quantity=Decimal(10), unit_price=3000)


@dataclass(frozen=True)
class Ana:
    service: UUID
    customer: UUID
    draft: UUID
    sent: UUID
    data: QuoteData


@pytest.fixture
def ana(db: Session) -> Ana:
    account_id = new_account(db).id
    service = catalog.add_service(db, account_id, SERVICE)
    customer = catalog.add_customer(db, account_id, CUSTOMER)
    data = QuoteData(customer_id=customer.id, items=[ITEM])
    draft, sent = (quotes.create(db, account_id, data, NOW) for _ in range(2))
    quotes.send(db, account_id, sent.id, NOW)
    return Ana(service.id, customer.id, draft.id, sent.id, data)


ATTACKS: dict[str, Callable[[Session, UUID, Ana], object]] = {
    "catalog.read_service": lambda db, me, ana: catalog.read_service(db, me, ana.service),
    "catalog.change_service": lambda db, me, ana: catalog.change_service(db, me, ana.service, SERVICE),
    "catalog.remove_service": lambda db, me, ana: catalog.remove_service(db, me, ana.service),
    "catalog.read_customer": lambda db, me, ana: catalog.read_customer(db, me, ana.customer),
    "catalog.change_customer": lambda db, me, ana: catalog.change_customer(db, me, ana.customer, CUSTOMER),
    "catalog.remove_customer": lambda db, me, ana: catalog.remove_customer(db, me, ana.customer),
    "quotes.create": lambda db, me, ana: quotes.create(db, me, ana.data, NOW),
    "quotes.read": lambda db, me, ana: quotes.read(db, me, ana.draft),
    "quotes.edit": lambda db, me, ana: quotes.edit(db, me, ana.draft, ana.data),
    "quotes.delete": lambda db, me, ana: quotes.delete(db, me, ana.draft),
    "quotes.send": lambda db, me, ana: quotes.send(db, me, ana.draft, NOW),
    "quotes.revise": lambda db, me, ana: quotes.revise(db, me, ana.sent, Status.SENT, NOW),
}
LISTS: dict[str, Callable[[Session, UUID], object]] = {
    "quotes.list_quotes": lambda db, me: quotes.list_quotes(db, me, None, NOW).rows,
    "quotes.overview": lambda db, me: [n for n in quotes.overview(db, me, NOW).counts.values() if n],
    "catalog.list_services": catalog.list_services,
    "catalog.list_customers": catalog.list_customers,
}
# These receive nothing that could belong to another account.
HARMLESS = {
    "catalog.add_service",
    "catalog.add_customer",
    "accounts.start_session",
    "accounts.change_business",
    "accounts.read_logo",
    "accounts.change_logo",
    "accounts.remove_logo",
}


def snapshot(db: Session) -> list[object]:
    db.expire_all()
    return [
        db.execute(select(table).order_by(*table.primary_key)).all() for table in Base.metadata.sorted_tables
    ]


@pytest.mark.parametrize("name", ATTACKS)
def test_what_belongs_to_another_account_does_not_exist(db: Session, ana: Ana, name: str) -> None:
    bruno = new_account(db).id
    before = snapshot(db)

    with pytest.raises(NotFound):
        ATTACKS[name](db, bruno, ana)

    db.flush()
    assert snapshot(db) == before


@pytest.mark.usefixtures("ana")
@pytest.mark.parametrize("name", LISTS)
def test_lists_have_only_what_belongs_to_the_account(db: Session, name: str) -> None:
    assert LISTS[name](db, new_account(db).id) == []


def test_a_draft_does_not_take_a_customer_of_another_account(db: Session, ana: Ana) -> None:
    bruno = new_account(db).id
    own = catalog.add_customer(db, bruno, CUSTOMER)
    draft = quotes.create(db, bruno, QuoteData(customer_id=own.id, items=[ITEM]), NOW)

    with pytest.raises(NotFound):
        quotes.edit(db, bruno, draft.id, ana.data)


def test_every_operation_of_an_account_is_in_this_file() -> None:
    def operations(module: ModuleType) -> set[str]:
        name = module.__name__.removeprefix("buddi.")
        return {
            f"{name}.{function}"
            for function, value in inspect.getmembers(module, inspect.isfunction)
            if value.__module__ == module.__name__
            and not function.startswith("_")
            and "account_id" in inspect.signature(value).parameters
        }

    found = operations(accounts) | operations(catalog) | operations(quotes)
    assert found == ATTACKS.keys() | LISTS.keys() | HARMLESS


def test_the_snapshot_sees_the_data(db: Session, ana: Ana) -> None:
    assert ana.draft
    assert db.scalar(select(func.count()).select_from(Base.metadata.tables["quote"])) == 2
    assert any(snapshot(db))
