from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from pydantic import BaseModel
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


class Model:
    """Plays a language model that always finds the same items."""

    def __init__(self, *items: dict[str, Any]) -> None:
        self.items = items
        self.content = ""

    def ask[T: BaseModel](self, answer: type[T], instructions: str, content: str) -> T:  # noqa: ARG002
        self.content = content
        return answer.model_validate({"items": self.items})
