from fastapi import APIRouter, Request, Response

from ditou import accounts
from ditou.accounts import SESSION_LENGTH, EmailTaken, NewAccount, WrongCredentials
from ditou.limits import TooMany
from ditou.web.deps import COOKIE, Db, Form, Now
from ditou.web.forms import Invalid, read
from ditou.web.pages import redirect, render

router = APIRouter()


@router.get("/")
def home() -> Response:
    return redirect("/orcamentos")


@router.get("/entrar")
def login_page(request: Request) -> Response:
    return render(request, "login.html", form={})


@router.post("/entrar")
def log_in(request: Request, db: Db, now: Now, form: Form) -> Response:
    try:
        code = accounts.log_in(db, str(form.get("email", "")), str(form.get("password", "")), now)
    except WrongCredentials:
        return render(request, "login.html", status=422, form=form, problem="E-mail ou senha incorretos.")
    except TooMany:
        problem = "Muitas tentativas com este e-mail. Espere 15 minutos e tente de novo."
        return render(request, "login.html", status=429, form=form, problem=problem)
    return _enter(request, code)


@router.get("/criar-conta")
def sign_up_page(request: Request) -> Response:
    return render(request, "sign_up.html", form={}, problems={})


@router.post("/criar-conta")
def sign_up(request: Request, db: Db, now: Now, form: Form) -> Response:
    try:
        account = accounts.sign_up(db, read(NewAccount, form), now)
    except Invalid as invalid:
        problems = invalid.problems
    except EmailTaken:
        problems = {"email": "Já existe uma conta com este e-mail."}
    else:
        return _enter(request, accounts.start_session(db, account.id, now))
    return render(request, "sign_up.html", status=422, form=form, problems=problems)


@router.post("/sair")
def log_out(request: Request, db: Db) -> Response:
    accounts.log_out(db, request.cookies.get(COOKIE, ""))
    response = redirect("/entrar")
    response.delete_cookie(COOKIE)
    return response


def _enter(request: Request, code: str) -> Response:
    response = redirect("/orcamentos")
    response.set_cookie(
        COOKIE,
        code,
        max_age=int(SESSION_LENGTH.total_seconds()),
        secure=request.app.state.settings.public_url.startswith("https://"),
        httponly=True,
        samesite="lax",
    )
    return response
