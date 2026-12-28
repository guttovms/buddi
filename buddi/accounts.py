import secrets
from datetime import datetime, timedelta
from hashlib import sha256
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from pydantic import BaseModel, BeforeValidator, EmailStr, Field, SecretStr
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from buddi.fields import Name
from buddi.models import Account, LoginSession

SESSION_LENGTH = timedelta(days=30)

_hasher = PasswordHasher()
# Checked when the email is unknown, so that both failures take the same time.
_NOBODY = _hasher.hash(secrets.token_urlsafe())


class EmailTaken(Exception):
    pass


class WrongCredentials(Exception):
    def __init__(self) -> None:
        super().__init__("wrong email or password")


def _normal(email: str) -> str:
    return email.strip().lower()


class NewAccount(BaseModel):
    email: Annotated[EmailStr, BeforeValidator(_normal)]
    password: SecretStr = Field(min_length=10, max_length=200)
    business_name: Name


def sign_up(db: Session, data: NewAccount, now: datetime) -> Account:
    account = Account(
        email=data.email,
        password_hash=_hasher.hash(data.password.get_secret_value()),
        business_name=data.business_name,
        created_at=now,
    )
    try:
        with db.begin_nested():
            db.add(account)
    except IntegrityError:
        raise EmailTaken from None
    return account


def log_in(db: Session, email: str, password: str, now: datetime) -> str:
    account = db.scalar(select(Account).where(Account.email == _normal(email)))
    try:
        _hasher.verify(account.password_hash if account else _NOBODY, password)
    except VerifyMismatchError:
        raise WrongCredentials from None
    if account is None:
        raise WrongCredentials
    code = secrets.token_urlsafe(32)
    db.add(LoginSession(token_hash=_digest(code), account_id=account.id, expires_at=now + SESSION_LENGTH))
    db.flush()
    return code


def whose(db: Session, code: str, now: datetime) -> Account | None:
    return db.scalar(
        select(Account)
        .join(LoginSession, LoginSession.account_id == Account.id)
        .where(LoginSession.token_hash == _digest(code), LoginSession.expires_at > now)
    )


def log_out(db: Session, code: str) -> None:
    db.execute(delete(LoginSession).where(LoginSession.token_hash == _digest(code)))


def _digest(code: str) -> str:
    return sha256(code.encode()).hexdigest()
