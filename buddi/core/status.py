from datetime import UTC, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

BRASILIA = ZoneInfo("America/Sao_Paulo")


class Status(StrEnum):
    DRAFT = "draft"
    SENT = "sent"
    APPROVED = "approved"
    DECLINED = "declined"


class Situation(StrEnum):
    """What people see: a sent quote expires without any change in the database."""

    DRAFT = "draft"
    SENT = "sent"
    APPROVED = "approved"
    DECLINED = "declined"
    EXPIRED = "expired"


class Actor(StrEnum):
    ACCOUNT = "account"
    CUSTOMER = "customer"


class Change(StrEnum):
    SEND = "send"
    APPROVE = "approve"
    DECLINE = "decline"
    REVISE = "revise"

    @property
    def actor(self) -> Actor:
        return Actor.CUSTOMER if self in (Change.APPROVE, Change.DECLINE) else Actor.ACCOUNT


class NotAllowed(Exception):
    def __init__(self, status: Status, change: Change) -> None:
        super().__init__(f"cannot {change} a quote that is {status}")


_ALLOWED = {
    (Status.DRAFT, Change.SEND): Status.SENT,
    (Status.SENT, Change.APPROVE): Status.APPROVED,
    (Status.SENT, Change.DECLINE): Status.DECLINED,
    (Status.SENT, Change.REVISE): Status.DRAFT,
    (Status.APPROVED, Change.REVISE): Status.DRAFT,
    (Status.DECLINED, Change.REVISE): Status.DRAFT,
}


def after(status: Status, change: Change) -> Status:
    try:
        return _ALLOWED[status, change]
    except KeyError:
        raise NotAllowed(status, change) from None


def expires_at(sent_at: datetime, days: int) -> datetime:
    """First instant when the quote is no longer valid."""
    last_day = sent_at.astimezone(BRASILIA).date() + timedelta(days=days)
    return datetime.combine(last_day + timedelta(days=1), time(), BRASILIA).astimezone(UTC)
