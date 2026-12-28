from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from buddi import accounts, catalog, quotes
from buddi.catalog import CustomerData, ServiceData
from buddi.quotes import ItemData, QuoteData
from buddi.settings import Settings
from buddi.web.app import create_app
from buddi.web.deps import COOKIE, clock
from tests.factories import Model, new_account

NOW = datetime(2026, 12, 28, 15, 0, tzinfo=UTC)


class Office:
    """A business with a session open in the browser."""

    def __init__(self, app: FastAPI, sessions: sessionmaker[Session]) -> None:
        self.sessions = sessions
        self.browser = TestClient(app, follow_redirects=False)
        with sessions.begin() as db:
            self.id: UUID = new_account(db).id
            self.browser.cookies.set(COOKIE, accounts.start_session(db, self.id, NOW))
            self.customer: UUID = catalog.add_customer(
                db, self.id, CustomerData(name="Rafael Lima", phone="(48) 99999-0000")
            ).id
            self.service: UUID = catalog.add_service(
                db, self.id, ServiceData(name="Pintura de parede", unit="m²", unit_price=3000)
            ).id

    def draft(self) -> UUID:
        item = ItemData(name="Pintura de parede", unit="m²", quantity=Decimal(80), unit_price=3000)
        with self.sessions.begin() as db:
            return quotes.create(db, self.id, QuoteData(customer_id=self.customer, items=[item]), NOW).id

    def sent(self) -> tuple[UUID, str]:
        with self.sessions.begin() as db:
            quote = quotes.send(db, self.id, self.draft(), NOW)
            assert quote.link_code
            return quote.id, quote.link_code


@pytest.fixture
def app(sessions: sessionmaker[Session]) -> FastAPI:
    settings = Settings(database_url="unused", public_url="https://buddi.example")
    app = create_app(settings, sessions, Model(), None)
    app.dependency_overrides[clock] = lambda: NOW
    return app


@pytest.fixture
def visitor(app: FastAPI) -> Iterator[TestClient]:
    """Someone without a session, such as the customer who opens the link."""
    with TestClient(app, base_url="https://testserver", follow_redirects=False) as client:
        yield client


@pytest.fixture
def new_office(app: FastAPI, sessions: sessionmaker[Session]) -> Callable[[], Office]:
    return lambda: Office(app, sessions)


@pytest.fixture
def office(new_office: Callable[[], Office]) -> Office:
    return new_office()
