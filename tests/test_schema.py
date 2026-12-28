from datetime import UTC, datetime

import pytest
from alembic import command
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from buddi.db import alembic_config
from buddi.models import Account, Customer, Quote

NOW = datetime(2026, 12, 28, 15, 0, tzinfo=UTC)


def account(email: str) -> Account:
    return Account(email=email, password_hash="x", business_name="Silva Pinturas", created_at=NOW)


def test_migrations_create_exactly_what_the_models_describe(engine: Engine) -> None:
    with engine.connect() as connection:
        command.check(alembic_config(connection))


def test_database_refuses_a_quote_with_a_customer_of_another_account(db: Session) -> None:
    ana, bruno = account("ana@example.com"), account("bruno@example.com")
    db.add_all([ana, bruno])
    db.flush()
    customer = Customer(account_id=bruno.id, name="Rafael")
    db.add(customer)
    db.flush()

    db.add(Quote(account_id=ana.id, customer_id=customer.id, number=1, created_at=NOW))

    with pytest.raises(IntegrityError, match="fk_quote_customer"):
        db.flush()
