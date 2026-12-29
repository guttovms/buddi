import secrets
from datetime import datetime, timedelta
from hashlib import sha256
from typing import Annotated
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from pydantic import BaseModel, BeforeValidator, EmailStr, Field, SecretStr
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from buddi import limits
from buddi.fields import Name, Short
from buddi.models import Account, LoginSession, Logo

SESSION_LENGTH = timedelta(days=30)
LOGO_LIMIT = 512 * 1024
LOGIN_ATTEMPTS = 10
LOGIN_WINDOW = timedelta(minutes=15)

_hasher = PasswordHasher()
# Checked when the email is unknown, so that both failures take the same time.
_NOBODY = _hasher.hash(secrets.token_urlsafe())


class EmailTaken(Exception):
    pass


class WrongCredentials(Exception):
    def __init__(self) -> None:
        super().__init__("wrong email or password")


class InvalidLogo(Exception):
    pass


def _normal(email: str) -> str:
    return email.strip().lower()


class NewAccount(BaseModel):
    email: Annotated[EmailStr, BeforeValidator(_normal)]
    password: SecretStr = Field(min_length=10, max_length=200)
    business_name: Name


class BusinessData(BaseModel):
    business_name: Name
    phone: Short = ""
    city: Short = ""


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
    # Counted before the password is checked, and without storing emails that people mistype.
    attempts = f"login:{_digest(_normal(email))}"
    limits.take(db, attempts, LOGIN_ATTEMPTS, LOGIN_WINDOW, now)
    account = db.scalar(select(Account).where(Account.email == _normal(email)))
    try:
        _hasher.verify(account.password_hash if account else _NOBODY, password)
    except VerifyMismatchError:
        raise WrongCredentials from None
    if account is None:
        raise WrongCredentials
    limits.give_back(db, attempts)
    return start_session(db, account.id, now)


def start_session(db: Session, account_id: UUID, now: datetime) -> str:
    code = secrets.token_urlsafe(32)
    db.add(LoginSession(token_hash=_digest(code), account_id=account_id, expires_at=now + SESSION_LENGTH))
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


def change_business(db: Session, account_id: UUID, data: BusinessData) -> None:
    account = db.get_one(Account, account_id)
    account.business_name = data.business_name
    account.phone = data.phone
    account.city = data.city
    db.flush()


def read_logo(db: Session, account_id: UUID) -> Logo | None:
    return db.get(Logo, account_id)


def change_logo(db: Session, account_id: UUID, content: bytes) -> None:
    kind = _image_kind(content)
    if kind is None or len(content) > LOGO_LIMIT:
        raise InvalidLogo
    db.merge(Logo(account_id=account_id, kind=kind, content=content))
    db.flush()


def remove_logo(db: Session, account_id: UUID) -> None:
    db.execute(delete(Logo).where(Logo.account_id == account_id))


def _image_kind(content: bytes) -> str | None:
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return "image/webp"
    return None


def _digest(code: str) -> str:
    return sha256(code.encode()).hexdigest()
