"""Two people act at the same instant, on a real PostgreSQL."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from threading import Barrier
from uuid import UUID

import pytest
from sqlalchemy.orm import Session, sessionmaker

from ditou import catalog, quotes
from ditou.catalog import CustomerData
from ditou.core.status import Status
from ditou.errors import Reason, Refused
from ditou.quotes import ItemData, QuoteData
from tests.factories import new_account

NOW = datetime(2026, 12, 28, 15, 0, tzinfo=UTC)
ROUNDS = 100

type Action = Callable[[Session], object]


class Race:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self.sessions = sessions
        with sessions.begin() as db:
            self.account_id = new_account(db).id
            customer = catalog.add_customer(db, self.account_id, CustomerData(name="Rafael"))
            item = ItemData(name="Pintura", unit="m²", quantity=Decimal(10), unit_price=3000)
            self.data = QuoteData(customer_id=customer.id, items=[item])

    def sent(self) -> tuple[UUID, str]:
        with self.sessions.begin() as db:
            quote = quotes.create(db, self.account_id, self.data, NOW)
            quotes.send(db, self.account_id, quote.id, NOW)
            assert quote.link_code
            return quote.id, quote.link_code

    def run(self, *actions: Action) -> list[bool]:
        """Starts all the actions together and tells which ones were accepted."""
        barrier = Barrier(len(actions))

        def act(action: Action) -> bool:
            try:
                with self.sessions.begin() as db:
                    db.connection()
                    barrier.wait(timeout=10)
                    action(db)
            except Refused:
                return False
            return True

        with ThreadPoolExecutor(len(actions)) as pool:
            return list(pool.map(act, actions))

    def result(self, quote_id: UUID) -> tuple[Status, list[Status]]:
        with self.sessions() as db:
            quote = quotes.read(db, self.account_id, quote_id)
            return quote.status, [event.after for event in quote.events[2:]]


@pytest.fixture
def race(sessions: sessionmaker[Session]) -> Race:
    return Race(sessions)


def answering(code: str, *, approve: bool) -> Action:
    return lambda db: quotes.answer(db, code, version=1, approve=approve, now=NOW)


def test_approve_against_revise(race: Race) -> None:
    def revising(quote_id: UUID) -> Action:
        return lambda db: quotes.revise(db, race.account_id, quote_id, Status.SENT, NOW)

    for _ in range(ROUNDS):
        quote_id, code = race.sent()

        approved, revised = race.run(answering(code, approve=True), revising(quote_id))

        assert approved is not revised
        winner = Status.APPROVED if approved else Status.DRAFT
        assert race.result(quote_id) == (winner, [winner])


def test_approve_against_decline(race: Race) -> None:
    for _ in range(ROUNDS):
        quote_id, code = race.sent()

        approved, declined = race.run(answering(code, approve=True), answering(code, approve=False))

        assert approved is not declined
        winner = Status.APPROVED if approved else Status.DECLINED
        assert race.result(quote_id) == (winner, [winner])


def test_approve_twice(race: Race) -> None:
    for _ in range(ROUNDS):
        quote_id, code = race.sent()

        assert race.run(*[answering(code, approve=True)] * 2) == [True, True]
        assert race.result(quote_id) == (Status.APPROVED, [Status.APPROVED])


def test_numbers_have_no_gap_or_repetition(race: Race) -> None:
    numbers: list[int] = []

    def create(db: Session) -> None:
        numbers.append(quotes.create(db, race.account_id, race.data, NOW).number)

    for _ in range(ROUNDS // 4):
        race.run(*[create] * 4)

    assert sorted(numbers) == list(range(1, ROUNDS + 1))


def test_what_was_read_before_the_change_does_not_decide(race: Race) -> None:
    quote_id, code = race.sent()

    with race.sessions.begin() as db:
        loaded = quotes.read(db, race.account_id, quote_id)
        race.run(answering(code, approve=True))
        assert loaded.status is Status.SENT

        with pytest.raises(Refused, match=Reason.CHANGED):
            quotes.revise(db, race.account_id, quote_id, Status.SENT, NOW)

    assert race.result(quote_id) == (Status.APPROVED, [Status.APPROVED])
