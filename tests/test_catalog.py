from datetime import UTC, datetime
from uuid import UUID, uuid7

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from buddi import catalog
from buddi.catalog import CustomerData, CustomerInUse, ServiceData
from buddi.errors import NotFound
from buddi.models import Quote
from tests.factories import new_account

NOW = datetime(2026, 12, 28, 15, 0, tzinfo=UTC)
PAINTING = ServiceData(name="Pintura de parede", unit="m²", unit_price=3000)
RAFAEL = CustomerData(name="Rafael", phone="(11) 90000-0000")


@pytest.fixture
def account_id(db: Session) -> UUID:
    return new_account(db).id


def test_lists_services_by_name(db: Session, account_id: UUID) -> None:
    catalog.add_service(db, account_id, PAINTING)
    catalog.add_service(db, account_id, PAINTING.model_copy(update={"name": "Massa corrida"}))

    assert [s.name for s in catalog.list_services(db, account_id)] == ["Massa corrida", "Pintura de parede"]


def test_changes_and_removes_a_service(db: Session, account_id: UUID) -> None:
    service = catalog.add_service(db, account_id, PAINTING)

    catalog.change_service(db, account_id, service.id, PAINTING.model_copy(update={"unit_price": 3500}))
    assert catalog.read_service(db, account_id, service.id).unit_price == 3500

    catalog.remove_service(db, account_id, service.id)
    with pytest.raises(NotFound):
        catalog.read_service(db, account_id, service.id)


def test_changes_and_removes_a_customer(db: Session, account_id: UUID) -> None:
    customer = catalog.add_customer(db, account_id, RAFAEL)

    catalog.change_customer(db, account_id, customer.id, RAFAEL.model_copy(update={"address": "Rua A, 1"}))
    assert [c.address for c in catalog.list_customers(db, account_id)] == ["Rua A, 1"]

    catalog.remove_customer(db, account_id, customer.id)
    assert catalog.list_customers(db, account_id) == []


def test_a_customer_with_quotes_stays(db: Session, account_id: UUID) -> None:
    customer = catalog.add_customer(db, account_id, RAFAEL)
    db.add(Quote(account_id=account_id, customer_id=customer.id, number=1, created_at=NOW))
    db.flush()

    with pytest.raises(CustomerInUse):
        catalog.remove_customer(db, account_id, customer.id)
    assert catalog.read_customer(db, account_id, customer.id)


def test_an_invented_id_is_not_found(db: Session, account_id: UUID) -> None:
    with pytest.raises(NotFound):
        catalog.read_service(db, account_id, uuid7())


@pytest.mark.parametrize("wrong", [{"name": " "}, {"unit": ""}, {"unit_price": -1}, {"unit_price": 10**9}])
def test_refuses_an_invalid_service(wrong: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ServiceData.model_validate(PAINTING.model_dump() | wrong)
