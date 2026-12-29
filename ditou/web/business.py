from typing import Annotated

from fastapi import APIRouter, File, Request, Response, UploadFile

from ditou import accounts
from ditou.accounts import LOGO_LIMIT, BusinessData, InvalidLogo
from ditou.errors import NotFound
from ditou.models import Logo
from ditou.web.deps import Db, Form, Me, Now
from ditou.web.forms import Invalid, read
from ditou.web.pages import panel, redirect

router = APIRouter(prefix="/negocio")


@router.get("")
def business(request: Request, db: Db, me: Me, now: Now) -> Response:
    form = {"business_name": me.business_name, "phone": me.phone, "city": me.city}
    has_logo = accounts.read_logo(db, me.id) is not None
    return panel(request, db, me, now, "business.html", form=form, problems={}, has_logo=has_logo)


@router.post("")
def change_business(request: Request, db: Db, me: Me, now: Now, form: Form) -> Response:
    try:
        accounts.change_business(db, me.id, read(BusinessData, form))
    except Invalid as invalid:
        has_logo = accounts.read_logo(db, me.id) is not None
        context = {"form": form, "problems": invalid.problems, "has_logo": has_logo}
        return panel(request, db, me, now, "business.html", status=422, **context)
    return redirect("/negocio?aviso=salvo")


@router.get("/logo")
def logo(db: Db, me: Me) -> Response:
    found = accounts.read_logo(db, me.id)
    if found is None:
        raise NotFound
    return image(found)


@router.post("/logo")
def change_logo(request: Request, db: Db, me: Me, now: Now, logo: Annotated[UploadFile, File()]) -> Response:
    try:
        accounts.change_logo(db, me.id, logo.file.read(LOGO_LIMIT + 1))
    except InvalidLogo:
        form = {"business_name": me.business_name, "phone": me.phone, "city": me.city}
        context = {
            "form": form,
            "problems": {"logo": "Escolha uma imagem PNG, JPEG ou WebP de até 512 KB."},
            "has_logo": accounts.read_logo(db, me.id) is not None,
        }
        return panel(request, db, me, now, "business.html", status=422, **context)
    return redirect("/negocio?aviso=salvo")


@router.post("/logo/apagar")
def remove_logo(db: Db, me: Me) -> Response:
    accounts.remove_logo(db, me.id)
    return redirect("/negocio?aviso=apagado")


def image(logo: Logo) -> Response:
    return Response(logo.content, media_type=logo.kind)
