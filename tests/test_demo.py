from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ditou import demo, quotes
from ditou.core.status import Situation
from ditou.models import Account


def test_the_demonstration_has_every_situation(db: Session) -> None:
    now = datetime(2026, 12, 28, 15, 0, tzinfo=UTC)

    demo.fill(db, now)

    account_id = db.scalars(select(Account.id)).one()
    counts = quotes.overview(db, account_id, now).counts
    assert counts == dict.fromkeys(Situation, 1) | {Situation.SENT: 2}
