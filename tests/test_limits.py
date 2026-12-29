from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from buddi import limits
from buddi.limits import TooMany
from buddi.models import Allowance

NOW = datetime(2026, 12, 28, 15, 0, tzinfo=UTC)
WINDOW = timedelta(minutes=15)


def allowed(db: Session, now: datetime = NOW, key: str = "door") -> bool:
    try:
        limits.take(db, key, 3, WINDOW, now)
    except TooMany:
        return False
    return True


def test_refuses_after_the_last_one(db: Session) -> None:
    assert [allowed(db) for _ in range(5)] == [True, True, True, False, False]
    assert allowed(db, key="window")


def test_starts_again_when_the_time_is_over(db: Session) -> None:
    for _ in range(4):
        allowed(db)

    assert not allowed(db, NOW + WINDOW - timedelta(seconds=1))
    assert [allowed(db, NOW + WINDOW) for _ in range(4)] == [True, True, True, False]


def test_giving_back_clears_the_count(db: Session) -> None:
    for _ in range(4):
        allowed(db)

    limits.give_back(db, "door")

    assert allowed(db)


def test_simultaneous_attempts_are_all_counted(sessions: sessionmaker[Session]) -> None:
    def attempt(_: int) -> bool:
        with sessions.begin() as db:
            return allowed(db)

    with ThreadPoolExecutor(10) as pool:
        assert sum(pool.map(attempt, range(50))) == 3


def test_forgets_only_what_is_over(db: Session) -> None:
    allowed(db, NOW - timedelta(days=1), "old")
    allowed(db, NOW - timedelta(hours=23), "recent")

    limits.forget(db, NOW)

    assert db.scalars(select(Allowance.key)).all() == ["recent"]
    assert db.scalar(select(func.count()).select_from(Allowance)) == 1
