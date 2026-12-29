from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from ditou import accounts
from ditou.accounts import LOGIN_ATTEMPTS, LOGIN_WINDOW, EmailTaken, NewAccount, WrongCredentials
from ditou.limits import TooMany
from ditou.models import Account, LoginSession

NOW = datetime(2026, 12, 28, 15, 0, tzinfo=UTC)
PASSWORD = "correct horse battery"


def ana(**changes: str) -> NewAccount:
    return NewAccount.model_validate(
        {"email": "ana@example.com", "password": PASSWORD, "business_name": "Silva Pinturas"} | changes
    )


def test_signs_up_and_logs_in(db: Session) -> None:
    account = accounts.sign_up(db, ana(), NOW)

    code = accounts.log_in(db, "ana@example.com", PASSWORD, NOW)

    assert accounts.whose(db, code, NOW) is account


def test_email_ignores_case_and_spaces(db: Session) -> None:
    accounts.sign_up(db, ana(email=" Ana@Example.com "), NOW)

    assert accounts.log_in(db, "ANA@example.com ", PASSWORD, NOW)
    with pytest.raises(EmailTaken):
        accounts.sign_up(db, ana(), NOW)


def test_a_taken_email_does_not_break_the_transaction(db: Session) -> None:
    accounts.sign_up(db, ana(), NOW)
    with pytest.raises(EmailTaken):
        accounts.sign_up(db, ana(), NOW)

    assert accounts.sign_up(db, ana(email="bruno@example.com"), NOW)


@pytest.mark.parametrize(
    ("email", "password"), [("ana@example.com", "wrong password"), ("nobody@example.com", PASSWORD)]
)
def test_wrong_password_and_unknown_email_look_the_same(db: Session, email: str, password: str) -> None:
    accounts.sign_up(db, ana(), NOW)

    with pytest.raises(WrongCredentials, match=r"^wrong email or password$"):
        accounts.log_in(db, email, password, NOW)


def test_session_ends_after_30_days(db: Session) -> None:
    accounts.sign_up(db, ana(), NOW)
    code = accounts.log_in(db, "ana@example.com", PASSWORD, NOW)

    assert accounts.whose(db, code, NOW + timedelta(days=30, seconds=-1))
    assert accounts.whose(db, code, NOW + timedelta(days=30)) is None


def test_log_out_ends_only_that_session(db: Session) -> None:
    accounts.sign_up(db, ana(), NOW)
    phone = accounts.log_in(db, "ana@example.com", PASSWORD, NOW)
    laptop = accounts.log_in(db, "ana@example.com", PASSWORD, NOW)

    accounts.log_out(db, phone)

    assert accounts.whose(db, phone, NOW) is None
    assert accounts.whose(db, laptop, NOW)


def test_an_invented_code_opens_nothing(db: Session) -> None:
    accounts.sign_up(db, ana(), NOW)

    assert accounts.whose(db, "invented", NOW) is None


def test_the_database_has_neither_the_password_nor_the_session_code(db: Session) -> None:
    accounts.sign_up(db, ana(), NOW)
    code = accounts.log_in(db, "ana@example.com", PASSWORD, NOW)

    assert PASSWORD not in db.scalars(select(Account.password_hash)).one()
    assert code not in db.scalars(select(LoginSession.token_hash)).one()


@pytest.mark.parametrize("wrong", [{"password": "short"}, {"email": "not-an-email"}, {"business_name": " "}])
def test_refuses_incomplete_data(wrong: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        ana(**wrong)


def test_the_password_does_not_show_up_in_logs() -> None:
    assert PASSWORD not in repr(ana())


def fail(db: Session, times: int, email: str = "ana@example.com") -> None:
    for _ in range(times):
        with pytest.raises(WrongCredentials):
            accounts.log_in(db, email, "wrong password", NOW)


def test_too_many_wrong_passwords_stop_even_the_right_one(db: Session) -> None:
    accounts.sign_up(db, ana(), NOW)
    fail(db, LOGIN_ATTEMPTS)

    with pytest.raises(TooMany):
        accounts.log_in(db, " ANA@example.com", PASSWORD, NOW)
    assert accounts.log_in(db, "ana@example.com", PASSWORD, NOW + LOGIN_WINDOW)


def test_the_right_password_clears_the_count(db: Session) -> None:
    accounts.sign_up(db, ana(), NOW)
    fail(db, LOGIN_ATTEMPTS - 1)
    accounts.log_in(db, "ana@example.com", PASSWORD, NOW)

    fail(db, LOGIN_ATTEMPTS)


def test_an_unknown_email_is_limited_in_the_same_way(db: Session) -> None:
    fail(db, LOGIN_ATTEMPTS, "nobody@example.com")

    with pytest.raises(TooMany):
        accounts.log_in(db, "nobody@example.com", PASSWORD, NOW)
