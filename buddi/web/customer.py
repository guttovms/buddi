from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from fastapi import Form as FormField
from sqlalchemy.orm import Session

from buddi import quotes
from buddi.core.brazil import whatsapp_number
from buddi.core.status import Situation
from buddi.errors import Refused
from buddi.web.business import image
from buddi.web.deps import Db, Now
from buddi.web.pages import redirect, render

router = APIRouter(prefix="/o/{code}")

SeenInForm = Annotated[int, FormField(alias="versao")]
SeenInLink = Annotated[int, Query(alias="versao")]


@router.get("")
def quote(request: Request, db: Db, now: Now, code: str) -> Response:
    return _show(request, db, now, code)


@router.get("/logo")
def logo(db: Db, code: str) -> Response:
    return image(quotes.customer_logo(db, code))


@router.post("/aprovar")
def approve(request: Request, db: Db, now: Now, code: str, version: SeenInForm) -> Response:
    return _answer(request, db, now, code, version, approve=True)


@router.get("/recusar")
def decline_page(request: Request, db: Db, now: Now, code: str, version: SeenInLink) -> Response:
    view = quotes.customer_view(db, code, now)
    if view.situation is not Situation.SENT:
        return redirect(f"/o/{code}")
    return render(request, "customer/decline.html", view=view, code=code, version=version)


@router.post("/recusar")
def decline(request: Request, db: Db, now: Now, code: str, version: SeenInForm) -> Response:
    return _answer(request, db, now, code, version, approve=False)


def _answer(
    request: Request, db: Session, now: datetime, code: str, version: int, *, approve: bool
) -> Response:
    try:
        quotes.answer(db, code, version, approve, now)
    except Refused:
        return _show(request, db, now, code, status=409)
    return redirect(f"/o/{code}")


def _show(request: Request, db: Session, now: datetime, code: str, status: int = 200) -> Response:
    view = quotes.customer_view(db, code, now)
    context = {"view": view, "code": code, "phone": whatsapp_number(view.business_phone)}
    response = render(request, "customer/quote.html", status=status, refused=status == 409, **context)
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response
