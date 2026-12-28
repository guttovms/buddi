from collections.abc import Sequence
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from buddi.errors import NotFound
from buddi.fields import Cents, Long, Name, Short, Unit
from buddi.models import Customer, Service


class ServiceData(BaseModel):
    name: Name
    description: Long = ""
    unit: Unit
    unit_price: Cents


class CustomerData(BaseModel):
    name: Name
    phone: Short = ""
    email: Short = ""
    address: Long = ""


class CustomerInUse(Exception):
    pass


def list_services(db: Session, account_id: UUID) -> Sequence[Service]:
    return _list(db, Service, account_id)


def read_service(db: Session, account_id: UUID, service_id: UUID) -> Service:
    return _read(db, Service, account_id, service_id)


def add_service(db: Session, account_id: UUID, data: ServiceData) -> Service:
    service = Service(account_id=account_id, **data.model_dump())
    db.add(service)
    db.flush()
    return service


def change_service(db: Session, account_id: UUID, service_id: UUID, data: ServiceData) -> None:
    _change(read_service(db, account_id, service_id), data)


def remove_service(db: Session, account_id: UUID, service_id: UUID) -> None:
    db.delete(read_service(db, account_id, service_id))
    db.flush()


def list_customers(db: Session, account_id: UUID) -> Sequence[Customer]:
    return _list(db, Customer, account_id)


def read_customer(db: Session, account_id: UUID, customer_id: UUID) -> Customer:
    return _read(db, Customer, account_id, customer_id)


def add_customer(db: Session, account_id: UUID, data: CustomerData) -> Customer:
    customer = Customer(account_id=account_id, **data.model_dump())
    db.add(customer)
    db.flush()
    return customer


def change_customer(db: Session, account_id: UUID, customer_id: UUID, data: CustomerData) -> None:
    _change(read_customer(db, account_id, customer_id), data)


def remove_customer(db: Session, account_id: UUID, customer_id: UUID) -> None:
    customer = read_customer(db, account_id, customer_id)
    try:
        with db.begin_nested():
            db.delete(customer)
    except IntegrityError:
        raise CustomerInUse from None


def _list[T: (Service, Customer)](db: Session, kind: type[T], account_id: UUID) -> Sequence[T]:
    return db.scalars(select(kind).where(kind.account_id == account_id).order_by(kind.name, kind.id)).all()


def _read[T: (Service, Customer)](db: Session, kind: type[T], account_id: UUID, wanted: UUID) -> T:
    found = db.scalar(select(kind).where(kind.account_id == account_id, kind.id == wanted))
    if found is None:
        raise NotFound
    return found


def _change(row: Service | Customer, data: BaseModel) -> None:
    for field, value in data.model_dump().items():
        setattr(row, field, value)
