from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session
from starlette.datastructures import FormData

from ditou import accounts
from ditou.models import Account

COOKIE = "session"


class LoginRequired(Exception):
    pass


def from_this_site(request: Request) -> None:
    """Refuses a form that another site submits with the visitor's session."""
    if request.method in ("GET", "HEAD"):
        return
    site = request.headers.get("sec-fetch-site")
    origin = request.headers.get("origin")
    if site is not None:
        allowed = site in ("same-origin", "none")
    else:
        allowed = origin is None or urlsplit(origin).netloc == request.headers.get("host")
    if not allowed:
        raise HTTPException(403)


def _database(request: Request) -> Iterator[Session]:
    with request.app.state.sessions.begin() as db:
        yield db


def clock() -> datetime:
    return datetime.now(UTC)


async def _form(request: Request) -> FormData:
    return await request.form(max_files=0)


# The transaction must end before the response leaves, or a failed save would look like a success.
Db = Annotated[Session, Depends(_database, scope="function")]
Now = Annotated[datetime, Depends(clock)]
Form = Annotated[FormData, Depends(_form)]


def signed_in(request: Request, db: Db, now: Now) -> Account:
    account = accounts.whose(db, request.cookies.get(COOKIE, ""), now)
    if account is None:
        raise LoginRequired
    return account


Me = Annotated[Account, Depends(signed_in)]
