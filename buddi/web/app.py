import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from time import perf_counter

from fastapi import Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session, sessionmaker
from starlette.exceptions import HTTPException

from buddi.errors import NotFound
from buddi.listening import Listener
from buddi.llm import Llm
from buddi.settings import Settings
from buddi.web import access, business, catalog, customer, quotes, talking
from buddi.web.deps import LoginRequired, from_this_site
from buddi.web.pages import redirect, render

BODY_LIMIT = 1024 * 1024
RECORDING_LIMIT = 5 * BODY_LIMIT
HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'self'; script-src 'self'; img-src 'self'; font-src 'self'; "
        "connect-src 'self'; "
        "form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
    ),
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
}

log = logging.getLogger("buddi.access")


def create_app(
    settings: Settings, sessions: sessionmaker[Session], llm: Llm, listener: Listener | None
) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, dependencies=[Depends(from_this_site)])
    app.state.settings = settings
    app.state.sessions = sessions
    app.state.llm = llm
    app.state.listener = listener
    app.middleware("http")(_around)
    app.mount("/assets", StaticFiles(directory=Path(__file__).parent / "assets"), name="assets")
    for module in (access, talking, quotes, catalog, business, customer):
        app.include_router(module.router)
    app.exception_handler(LoginRequired)(_log_in)
    app.exception_handler(NotFound)(_not_found)
    app.exception_handler(RequestValidationError)(_not_found)
    app.exception_handler(HTTPException)(_http_error)
    app.exception_handler(Exception)(_failure)
    return app


async def _around(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    start = perf_counter()
    limit = RECORDING_LIMIT if request.url.path == "/orcamentos/transcrever" else BODY_LIMIT
    if request.method == "POST" and not 0 <= _length(request) <= limit:
        response: Response = _error(request, 413)
    else:
        response = await call_next(request)
    response.headers.update(HEADERS)
    if not request.url.path.startswith("/assets/"):
        response.headers.setdefault("Cache-Control", "no-store")
        # The path itself could have the code of a customer's link.
        route = getattr(request.scope.get("route"), "path", "-")
        elapsed = (perf_counter() - start) * 1000
        log.info("%s %s %d %.0fms", request.method, route, response.status_code, elapsed)
    return response


def _length(request: Request) -> int:
    length = request.headers.get("content-length", "")
    return int(length) if length.isdecimal() else -1


def _log_in(_: Request, __: Exception) -> Response:
    return redirect("/entrar")


def _not_found(request: Request, _: Exception) -> Response:
    return _error(request, 404)


def _http_error(request: Request, error: HTTPException) -> Response:
    return _error(request, error.status_code)


def _failure(request: Request, _: Exception) -> Response:
    response = _error(request, 500)
    response.headers.update(HEADERS)
    return response


def _error(request: Request, status: int) -> Response:
    return render(request, "error.html", status=status, code=status)
