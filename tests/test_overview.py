from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy.orm import Session

from ditou import catalog, quotes
from ditou.catalog import CustomerData
from ditou.core.status import Situation
from ditou.models import Quote
from ditou.quotes import ItemData, QuoteData
from tests.factories import new_account

NOW = datetime(2026, 12, 28, 15, 0, tzinfo=UTC)


class Office:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.id: UUID = new_account(db).id
        self.customer = catalog.add_customer(db, self.id, CustomerData(name="Rafael")).id

    def quote(self, price: int, *names: str, at: datetime = NOW, days: int = 30) -> Quote:
        items = [ItemData(name=name, unit="un", quantity=Decimal(1), unit_price=price) for name in names]
        data = QuoteData(customer_id=self.customer, items=items, valid_days=days)
        return quotes.create(self.db, self.id, data, at)

    def sent(self, price: int, at: datetime = NOW, days: int = 30) -> Quote:
        return quotes.send(self.db, self.id, self.quote(price, "Pintura", at=at, days=days).id, at)

    def answered(self, price: int, *, approve: bool, at: datetime = NOW) -> Quote:
        quote = self.sent(price, at)
        assert quote.link_code
        quotes.answer(self.db, quote.link_code, version=1, approve=approve, now=at)
        return quote


@pytest.fixture
def office(db: Session) -> Office:
    return Office(db)


def test_each_list_has_its_situation(db: Session, office: Office) -> None:
    office.quote(100, "Pintura", "Massa")
    office.sent(200)
    office.sent(300, at=NOW - timedelta(days=5), days=1)
    office.answered(400, approve=True)
    office.answered(500, approve=False)

    lists = {
        situation: [
            (row.number, row.situation) for row in quotes.list_quotes(db, office.id, situation, NOW).rows
        ]
        for situation in Situation
    }

    assert lists == {
        Situation.DRAFT: [(1, Situation.DRAFT)],
        Situation.SENT: [(2, Situation.SENT)],
        Situation.EXPIRED: [(3, Situation.EXPIRED)],
        Situation.APPROVED: [(4, Situation.APPROVED)],
        Situation.DECLINED: [(5, Situation.DECLINED)],
    }
    assert quotes.overview(db, office.id, NOW).counts == dict.fromkeys(Situation, 1)


def test_a_row_describes_the_current_version(db: Session, office: Office) -> None:
    office.quote(100, "Pintura", "Massa", "Lixa")

    (row,) = quotes.list_quotes(db, office.id, None, NOW).rows

    assert (row.customer_name, row.first_item, row.items, row.total, row.since) == (
        "Rafael",
        "Pintura",
        3,
        300,
        NOW,
    )


def test_an_empty_draft_is_listed(db: Session, office: Office) -> None:
    office.quote(100)

    (row,) = quotes.list_quotes(db, office.id, None, NOW).rows

    assert (row.first_item, row.items, row.total) == (None, 0, 0)


def test_the_newest_come_first_in_pages(db: Session, office: Office) -> None:
    for _ in range(quotes.PAGE_SIZE + 1):
        office.quote(100)

    first = quotes.list_quotes(db, office.id, None, NOW)
    second = quotes.list_quotes(db, office.id, None, NOW, page=2)

    assert (len(first.rows), first.rows[0].number, first.more) == (
        quotes.PAGE_SIZE,
        quotes.PAGE_SIZE + 1,
        True,
    )
    assert ([row.number for row in second.rows], second.more) == ([1], False)


def test_open_value_ignores_what_expired(db: Session, office: Office) -> None:
    office.sent(200)
    office.sent(300, at=NOW - timedelta(days=5), days=1)

    assert quotes.overview(db, office.id, NOW).open_total == 200


def test_the_month_starts_in_brasilia(db: Session, office: Office) -> None:
    start = datetime(2026, 12, 1, 3, 0, tzinfo=UTC)
    office.answered(100, approve=True, at=start - timedelta(seconds=1))
    office.answered(200, approve=True, at=start)
    revised = office.answered(400, approve=True)
    quotes.revise(db, office.id, revised.id, revised.status, NOW)

    assert quotes.overview(db, office.id, NOW).approved_this_month == 200
