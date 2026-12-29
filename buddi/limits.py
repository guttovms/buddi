"""Counts how many times something happened, so that it can be refused after too many."""

from datetime import datetime, timedelta

from sqlalchemy import case, delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from buddi.models import Allowance

LONGEST = timedelta(days=1)


class TooMany(Exception):
    pass


def take(db: Session, key: str, most: int, window: timedelta, now: datetime) -> None:
    """Adds and reads in one operation, so that simultaneous attempts are all counted."""
    over = Allowance.started_at <= now - window
    used = db.scalar(
        insert(Allowance)
        .values(key=key, started_at=now, used=1)
        .on_conflict_do_update(
            index_elements=[Allowance.key],
            set_={
                Allowance.started_at: case((over, now), else_=Allowance.started_at),
                Allowance.used: case((over, 1), else_=Allowance.used + 1),
            },
        )
        .returning(Allowance.used)
    )
    if used is None or used > most:
        raise TooMany


def give_back(db: Session, key: str) -> None:
    db.execute(delete(Allowance).where(Allowance.key == key))


def forget(db: Session, now: datetime) -> None:
    db.execute(delete(Allowance).where(Allowance.started_at <= now - LONGEST))
