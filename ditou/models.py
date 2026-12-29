from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid7

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    MetaData,
    Numeric,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, MappedAsDataclass, mapped_column, relationship

from ditou.core.status import Actor, Status


def _text_enum(kind: type[StrEnum]) -> Enum:
    return Enum(
        kind, native_enum=False, length=10, values_callable=lambda members: [m.value for m in members]
    )


class Base(MappedAsDataclass, DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {  # noqa: RUF012
        datetime: DateTime(timezone=True),
        Decimal: Numeric(10, 2),
        Status: _text_enum(Status),
        Actor: _text_enum(Actor),
    }


class Account(Base, kw_only=True):
    __tablename__ = "account"

    id: Mapped[UUID] = mapped_column(primary_key=True, default_factory=uuid7, init=False)
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str] = mapped_column(repr=False)
    business_name: Mapped[str]
    phone: Mapped[str] = mapped_column(default="")
    city: Mapped[str] = mapped_column(default="")
    last_quote_number: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime]


class Logo(Base, kw_only=True):
    __tablename__ = "logo"

    account_id: Mapped[UUID] = mapped_column(ForeignKey("account.id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str]
    content: Mapped[bytes] = mapped_column(repr=False)


class LoginSession(Base, kw_only=True):
    __tablename__ = "login_session"

    token_hash: Mapped[str] = mapped_column(primary_key=True, repr=False)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("account.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime]


class Allowance(Base, kw_only=True):
    __tablename__ = "allowance"

    key: Mapped[str] = mapped_column(primary_key=True)
    started_at: Mapped[datetime]
    used: Mapped[int]


class Service(Base, kw_only=True):
    __tablename__ = "service"
    __table_args__ = (CheckConstraint("unit_price >= 0", "unit_price"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default_factory=uuid7, init=False)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("account.id"), index=True)
    name: Mapped[str]
    description: Mapped[str] = mapped_column(default="")
    unit: Mapped[str]
    unit_price: Mapped[int]


class Customer(Base, kw_only=True):
    __tablename__ = "customer"
    __table_args__ = (UniqueConstraint("account_id", "id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default_factory=uuid7, init=False)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("account.id"))
    name: Mapped[str]
    phone: Mapped[str] = mapped_column(default="")
    email: Mapped[str] = mapped_column(default="")
    address: Mapped[str] = mapped_column(default="")


class QuoteItem(Base, kw_only=True):
    __tablename__ = "quote_item"
    __table_args__ = (
        ForeignKeyConstraint(
            ["quote_id", "version"], ["quote_version.quote_id", "quote_version.number"], ondelete="CASCADE"
        ),
        CheckConstraint("quantity > 0", "quantity"),
        CheckConstraint("unit_price >= 0", "unit_price"),
    )

    quote_id: Mapped[UUID] = mapped_column(primary_key=True, init=False)
    version: Mapped[int] = mapped_column(primary_key=True, init=False)
    position: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    description: Mapped[str] = mapped_column(default="")
    unit: Mapped[str]
    quantity: Mapped[Decimal]
    unit_price: Mapped[int]
    total: Mapped[int] = mapped_column(BigInteger)


class QuoteVersion(Base, kw_only=True):
    __tablename__ = "quote_version"
    __table_args__ = (CheckConstraint("valid_days > 0", "valid_days"),)

    quote_id: Mapped[UUID] = mapped_column(
        ForeignKey("quote.id", ondelete="CASCADE"), primary_key=True, init=False
    )
    number: Mapped[int] = mapped_column(primary_key=True)
    payment_terms: Mapped[str] = mapped_column(default="")
    notes: Mapped[str] = mapped_column(default="")
    valid_days: Mapped[int]
    total: Mapped[int] = mapped_column(BigInteger)
    sent_at: Mapped[datetime | None] = mapped_column(default=None)
    expires_at: Mapped[datetime | None] = mapped_column(default=None)
    items: Mapped[list[QuoteItem]] = relationship(
        order_by=QuoteItem.position, cascade="all, delete-orphan", passive_deletes=True, default_factory=list
    )


class QuoteEvent(Base, kw_only=True):
    __tablename__ = "quote_event"

    id: Mapped[UUID] = mapped_column(primary_key=True, default_factory=uuid7, init=False)
    quote_id: Mapped[UUID] = mapped_column(ForeignKey("quote.id", ondelete="CASCADE"), index=True, init=False)
    version: Mapped[int]
    before: Mapped[Status | None]
    after: Mapped[Status]
    actor: Mapped[Actor]
    at: Mapped[datetime]


class Quote(Base, kw_only=True):
    __tablename__ = "quote"
    __table_args__ = (
        UniqueConstraint("account_id", "number"),
        ForeignKeyConstraint(["account_id", "customer_id"], ["customer.account_id", "customer.id"]),
        CheckConstraint("status IN ('draft', 'sent', 'approved', 'declined')", "status"),
        Index(None, "account_id", "customer_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default_factory=uuid7, init=False)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("account.id", name="fk_quote_account"))
    customer_id: Mapped[UUID]
    number: Mapped[int]
    status: Mapped[Status] = mapped_column(default=Status.DRAFT)
    version: Mapped[int] = mapped_column(default=1)
    link_code: Mapped[str | None] = mapped_column(unique=True, default=None, repr=False)
    created_at: Mapped[datetime]
    customer: Mapped[Customer] = relationship(init=False, viewonly=True)
    versions: Mapped[list[QuoteVersion]] = relationship(
        order_by=QuoteVersion.number, cascade="all, delete-orphan", passive_deletes=True, default_factory=list
    )
    events: Mapped[list[QuoteEvent]] = relationship(
        order_by=QuoteEvent.id, cascade="all, delete-orphan", passive_deletes=True, default_factory=list
    )

    @property
    def current(self) -> QuoteVersion:
        return self.versions[-1]
