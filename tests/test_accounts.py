from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from buddi import accounts
from buddi.accounts import EmailTaken, NewAccount, WrongCredentials
from buddi.models import Account, LoginSession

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
