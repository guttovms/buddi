from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from buddi.models import Account


def new_account(db: Session) -> Account:
    """An account without a usable password, because hashing one takes most of a test's time."""
    account = Account(
        email=f"{uuid4()}@example.com",
        password_hash="none",
        business_name="Silva Pinturas",
        created_at=datetime(2026, 12, 28, tzinfo=UTC),
    )
    db.add(account)
    db.flush()
    return account
