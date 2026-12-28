import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, and_, func, select, update
from sqlalchemy.orm import Session, selectinload

from buddi import catalog
from buddi.core.money import line_total
from buddi.core.status import BRASILIA, Actor, Change, Situation, Status, after, expires_at
from buddi.errors import NotFound, Reason, Refused
from buddi.fields import Cents, Long, Name, Unit
from buddi.models import Account, Customer, Logo, Quote, QuoteEvent, QuoteItem, QuoteVersion

PAGE_SIZE = 25

Quantity = Annotated[Decimal, Field(gt=0, le=100_000, decimal_places=2)]


class ItemData(BaseModel):
    name: Name
    description: Long = ""
    unit: Unit
    quantity: Quantity
    unit_price: Cents


class QuoteData(BaseModel):
    customer_id: UUID
    items: Annotated[list[ItemData], Field(max_length=100)]
    payment_terms: Long = ""
    notes: Long = ""
    valid_days: Annotated[int, Field(ge=1, le=365)] = 30


@dataclass(frozen=True, slots=True)
class Row:
    id: UUID
    number: int
    customer_name: str
    situation: Situation
    total: int
    first_item: str | None
    items: int
    since: datetime


@dataclass(frozen=True, slots=True)
class Page:
    rows: Sequence[Row]
    more: bool


@dataclass(frozen=True, slots=True)
class Overview:
    counts: dict[Situation, int]
    open_total: int
    approved_this_month: int


@dataclass(frozen=True, slots=True)
class CustomerView:
    business_name: str
    business_phone: str
    business_city: str
    has_logo: bool
    customer_name: str
    number: int
    situation: Situation
    version: QuoteVersion | None


def list_quotes(
    db: Session, account_id: UUID, wanted: Situation | None, now: datetime, page: int = 1
) -> Page:
    of_version = and_(QuoteItem.quote_id == Quote.id, QuoteItem.version == Quote.version)
    query = (
        select(
            Quote.id,
            Quote.number,
            Quote.status,
            Customer.name,
            QuoteVersion.total,
            QuoteVersion.expires_at,
            select(QuoteItem.name).where(of_version, QuoteItem.position == 1).scalar_subquery(),
            select(func.count()).where(of_version).scalar_subquery(),
            select(func.max(QuoteEvent.at)).where(QuoteEvent.quote_id == Quote.id).scalar_subquery(),
        )
        .join(Customer, Customer.id == Quote.customer_id)
        .join(QuoteVersion, _is_current)
        .where(Quote.account_id == account_id)
        .order_by(Quote.number.desc())
        .limit(PAGE_SIZE + 1)
        .offset((page - 1) * PAGE_SIZE)
    )
    if wanted is not None:
        query = query.where(_is_in(wanted, now))
    rows = [
        Row(id, number, customer, _situation(status, end, now), total, first_item, items, since)
        for id, number, status, customer, total, end, first_item, items, since in db.execute(query)
    ]
    return Page(rows[:PAGE_SIZE], more=len(rows) > PAGE_SIZE)


def overview(db: Session, account_id: UUID, now: datetime) -> Overview:
    month = now.astimezone(BRASILIA).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    approved_in_month = (
        select(QuoteEvent.id)
        .where(
            QuoteEvent.quote_id == Quote.id,
            QuoteEvent.version == Quote.version,
            QuoteEvent.after == Status.APPROVED,
            QuoteEvent.at >= month,
        )
        .exists()
    )
    row = db.execute(
        select(
            *(func.count().filter(_is_in(situation, now)) for situation in Situation),
            func.coalesce(func.sum(QuoteVersion.total).filter(_is_in(Situation.SENT, now)), 0),
            func.coalesce(
                func.sum(QuoteVersion.total).filter(Quote.status == Status.APPROVED, approved_in_month), 0
            ),
        )
        .select_from(Quote)
        .join(QuoteVersion, _is_current)
        .where(Quote.account_id == account_id)
    ).one()
    *counts, open_total, approved = row
    return Overview(dict(zip(Situation, counts, strict=True)), int(open_total), int(approved))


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
        select(Quote, Account, select(Logo).where(Logo.account_id == Account.id).exists())
        .join(Account, Account.id == Quote.account_id)
        .where(Quote.link_code == link_code)
    ).one_or_none()
    if row is None:
        raise NotFound
    quote, account, has_logo = row
    return CustomerView(
        business_name=account.business_name,
        business_phone=account.phone,
        business_city=account.city,
        has_logo=has_logo,
        customer_name=quote.customer.name,
        number=quote.number,
        situation=situation(quote, now),
        version=None if quote.status is Status.DRAFT else quote.current,
    )


def customer_logo(db: Session, link_code: str) -> Logo:
    logo = db.scalar(
        select(Logo).join(Quote, Quote.account_id == Logo.account_id).where(Quote.link_code == link_code)
    )
    if logo is None:
        raise NotFound
    return logo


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
    return _situation(quote.status, quote.current.expires_at, now)


def _situation(status: Status, end: datetime | None, now: datetime) -> Situation:
    if status is Status.SENT and end is not None and now >= end:
        return Situation.EXPIRED
    return Situation(status)


def _is_in(situation: Situation, now: datetime) -> ColumnElement[bool]:
    match situation:
        case Situation.EXPIRED:
            return and_(Quote.status == Status.SENT, QuoteVersion.expires_at <= now)
        case Situation.SENT:
            return and_(Quote.status == Status.SENT, QuoteVersion.expires_at > now)
        case _:
            return Quote.status == Status(situation)


_is_current = and_(QuoteVersion.quote_id == Quote.id, QuoteVersion.number == Quote.version)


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
