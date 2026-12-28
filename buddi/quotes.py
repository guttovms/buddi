import secrets
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, select, update
from sqlalchemy.orm import Session, selectinload

from buddi import catalog
from buddi.core.money import line_total
from buddi.core.status import Actor, Change, Situation, Status, after, expires_at
from buddi.errors import NotFound, Reason, Refused
from buddi.fields import Cents, Long, Name, Unit
from buddi.models import Account, Quote, QuoteEvent, QuoteItem, QuoteVersion


class ItemData(BaseModel):
    name: Name
    description: Long = ""
    unit: Unit
    quantity: Annotated[Decimal, Field(gt=0, le=100_000, decimal_places=2)]
    unit_price: Cents


class QuoteData(BaseModel):
    customer_id: UUID
    items: Annotated[list[ItemData], Field(max_length=100)]
    payment_terms: Long = ""
    notes: Long = ""
    valid_days: Annotated[int, Field(ge=1, le=365)] = 30


@dataclass(frozen=True, slots=True)
class CustomerView:
    business_name: str
    customer_name: str
    number: int
    situation: Situation
    version: QuoteVersion | None


def create(db: Session, account_id: UUID, data: QuoteData, now: datetime) -> Quote:
    catalog.read_customer(db, account_id, data.customer_id)
    number = db.scalars(
        update(Account)
        .where(Account.id == account_id)
        .values(last_quote_number=Account.last_quote_number + 1)
        .returning(Account.last_quote_number)
    ).one()
    version = QuoteVersion(number=1, valid_days=data.valid_days, total=0)
    _fill(version, data)
    quote = Quote(
        account_id=account_id,
        customer_id=data.customer_id,
        number=number,
        created_at=now,
        versions=[version],
        events=[QuoteEvent(version=1, before=None, after=Status.DRAFT, actor=Actor.ACCOUNT, at=now)],
    )
    db.add(quote)
    db.flush()
    return quote


def read(db: Session, account_id: UUID, quote_id: UUID) -> Quote:
    quote = db.scalar(select(Quote).where(Quote.account_id == account_id, Quote.id == quote_id))
    if quote is None:
        raise NotFound
    return quote


def edit(db: Session, account_id: UUID, quote_id: UUID, data: QuoteData) -> Quote:
    quote = _lock_own(db, account_id, quote_id)
    if quote.status is not Status.DRAFT:
        raise Refused(Reason.NOT_DRAFT)
    if data.customer_id != quote.customer_id:
        if quote.version > 1:
            raise Refused(Reason.CUSTOMER_FIXED)
        catalog.read_customer(db, account_id, data.customer_id)
        quote.customer_id = data.customer_id
    _fill(quote.current, data)
    db.flush()
    return quote


def delete(db: Session, account_id: UUID, quote_id: UUID) -> None:
    quote = _lock_own(db, account_id, quote_id)
    if quote.status is not Status.DRAFT or quote.version > 1:
        raise Refused(Reason.ALREADY_SENT)
    db.delete(quote)
    db.flush()


def send(db: Session, account_id: UUID, quote_id: UUID, now: datetime) -> Quote:
    quote = _lock_own(db, account_id, quote_id)
    current = quote.current
    if quote.status is Status.DRAFT and not current.items:
        raise Refused(Reason.EMPTY)
    _apply(quote, Change.SEND, now)
    current.sent_at = now
    current.expires_at = expires_at(now, current.valid_days)
    quote.link_code = quote.link_code or secrets.token_urlsafe(32)
    db.flush()
    return quote


def revise(db: Session, account_id: UUID, quote_id: UUID, seen: Status, now: datetime) -> Quote:
    """Opens a new version, unless the quote changed after the page that shows `seen` was loaded."""
    quote = _lock_own(db, account_id, quote_id)
    if quote.status is not seen:
        raise Refused(Reason.CHANGED)
    old = quote.current
    quote.version += 1
    _apply(quote, Change.REVISE, now)
    quote.versions.append(
        QuoteVersion(
            number=quote.version,
            payment_terms=old.payment_terms,
            notes=old.notes,
            valid_days=old.valid_days,
            total=old.total,
            items=[
                QuoteItem(
                    position=item.position,
                    name=item.name,
                    description=item.description,
                    unit=item.unit,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    total=item.total,
                )
                for item in old.items
            ],
        )
    )
    db.flush()
    return quote


def customer_view(db: Session, link_code: str, now: datetime) -> CustomerView:
    row = db.execute(
        select(Quote, Account.business_name)
        .join(Account, Account.id == Quote.account_id)
        .where(Quote.link_code == link_code)
    ).one_or_none()
    if row is None:
        raise NotFound
    quote, business_name = row
    return CustomerView(
        business_name=business_name,
        customer_name=quote.customer.name,
        number=quote.number,
        situation=situation(quote, now),
        version=None if quote.status is Status.DRAFT else quote.current,
    )


def answer(db: Session, link_code: str, version: int, approve: bool, now: datetime) -> None:
    quote = _lock(db, Quote.link_code == link_code)
    change = Change.APPROVE if approve else Change.DECLINE
    if version != quote.version:
        raise Refused(Reason.CHANGED)
    if quote.status is after(Status.SENT, change):
        return
    if situation(quote, now) is not Situation.SENT:
        raise Refused(Reason.CHANGED)
    _apply(quote, change, now)
    db.flush()


def situation(quote: Quote, now: datetime) -> Situation:
    end = quote.current.expires_at
    if quote.status is Status.SENT and end is not None and now >= end:
        return Situation.EXPIRED
    return Situation(quote.status)


def _fill(version: QuoteVersion, data: QuoteData) -> None:
    version.payment_terms = data.payment_terms
    version.notes = data.notes
    version.valid_days = data.valid_days
    version.items = [
        QuoteItem(position=position, total=line_total(item.quantity, item.unit_price), **item.model_dump())
        for position, item in enumerate(data.items, start=1)
    ]
    version.total = sum(item.total for item in version.items)


def _apply(quote: Quote, change: Change, now: datetime) -> None:
    before = quote.status
    quote.status = after(before, change)
    quote.events.append(
        QuoteEvent(version=quote.version, before=before, after=quote.status, actor=change.actor, at=now)
    )


def _lock_own(db: Session, account_id: UUID, quote_id: UUID) -> Quote:
    return _lock(db, Quote.account_id == account_id, Quote.id == quote_id)


def _lock(db: Session, *which: ColumnElement[bool]) -> Quote:
    """Holds the quote until the transaction ends and reads it again, so that nobody decides on old data."""
    quote = db.scalar(
        select(Quote)
        .where(*which)
        .options(selectinload(Quote.versions).selectinload(QuoteVersion.items))
        .with_for_update(of=Quote)
        .execution_options(populate_existing=True)
    )
    if quote is None:
        raise NotFound
    return quote
