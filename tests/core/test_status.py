from datetime import UTC, datetime, timedelta
from itertools import product

import pytest

from buddi.core.status import Actor, Change, NotAllowed, Status, after, expires_at

ALLOWED = {
    (Status.DRAFT, Change.SEND): Status.SENT,
    (Status.SENT, Change.APPROVE): Status.APPROVED,
    (Status.SENT, Change.DECLINE): Status.DECLINED,
    (Status.SENT, Change.REVISE): Status.DRAFT,
    (Status.APPROVED, Change.REVISE): Status.DRAFT,
    (Status.DECLINED, Change.REVISE): Status.DRAFT,
}


@pytest.mark.parametrize(("status", "change"), list(product(Status, Change)))
def test_only_the_listed_changes_are_allowed(status: Status, change: Change) -> None:
    if (status, change) in ALLOWED:
        assert after(status, change) == ALLOWED[status, change]
    else:
        with pytest.raises(NotAllowed):
            after(status, change)


def test_only_the_customer_answers() -> None:
    assert {change for change in Change if change.actor is Actor.CUSTOMER} == {Change.APPROVE, Change.DECLINE}


def test_validity_ends_with_the_last_day_in_brasilia() -> None:
    sent = datetime(2026, 12, 28, 15, 0, tzinfo=UTC)

    end = expires_at(sent, days=10)

    assert end == datetime(2027, 1, 8, 3, 0, tzinfo=UTC)


def test_late_night_in_brasilia_still_counts_as_the_same_day() -> None:
    before_midnight = datetime(2026, 12, 29, 2, 59, tzinfo=UTC)

    assert expires_at(before_midnight, days=1) == datetime(2026, 12, 30, 3, 0, tzinfo=UTC)
    assert expires_at(before_midnight + timedelta(minutes=1), days=1) == datetime(
        2026, 12, 31, 3, 0, tzinfo=UTC
    )
