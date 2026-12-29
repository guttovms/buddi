import logging
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StringConstraints
from sqlalchemy.orm import Session, sessionmaker

from ditou import catalog, limits
from ditou.drafting import suggest
from ditou.limits import TooMany
from ditou.listening import LONGEST, Problem, Unusable
from ditou.llm import LlmError, Unavailable
from ditou.web.deps import Form, Now, signed_in
from ditou.web.forms import Invalid, read
from ditou.web.pages import panel
from ditou.web.quotes import Draft, Line, form_page

router = APIRouter(prefix="/orcamentos")
log = logging.getLogger("ditou.ai")

UNUSABLE = {
    Problem.SILENT: "Não ouvi nenhuma fala na gravação. Tente de novo mais perto do microfone.",
    Problem.TOO_LONG: "A gravação passou de dois minutos. Grave em partes: o texto vai se somando.",
    Problem.UNREADABLE: "O navegador gravou em um formato que não consigo ler. Digite o serviço.",
}
NO_ANSWER = "O rascunho não pôde ser montado agora. Seu texto continua aqui: tente de novo ou preencha à mão."
NO_MORE = "O limite de hoje para montar orçamentos pela fala acabou. Preencha à mão ou volte amanhã."
NOTHING_FOUND = "Nenhum serviço foi encontrado neste texto. Diga o que será feito e a quantidade."


class Speech(BaseModel):
    speech: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


async def _body(request: Request) -> bytes:
    return await request.body()


def _sessions(request: Request) -> sessionmaker[Session]:
    sessions: sessionmaker[Session] = request.app.state.sessions
    return sessions


# These routes open their own transactions, so that none stays open while a model works.
Sessions = Annotated[sessionmaker[Session], Depends(_sessions)]


@router.get("/falar")
def talk(request: Request, sessions: Sessions, now: Now) -> Response:
    return _page(request, sessions, now)


@router.post("/falar")
def draft(request: Request, sessions: Sessions, now: Now, form: Form) -> Response:
    with sessions.begin() as db:
        services = catalog.list_services(db, signed_in(request, db, now).id)
    typed = str(form.get("speech", ""))
    try:
        speech = read(Speech, {"speech": typed}).speech
    except Invalid as invalid:
        return _page(request, sessions, now, typed, problem=invalid.problems["speech"], status=422)
    if not services:
        return _page(request, sessions, now, typed, status=422)
    try:
        _take(request, sessions, now, "draft")
    except TooMany:
        return _page(request, sessions, now, typed, notice=NO_MORE, status=429)
    try:
        suggestions = suggest(request.app.state.llm, speech, services)
    except LlmError as error:
        log.warning("No draft: %s", error if isinstance(error, Unavailable) else "answers out of format")
        return _page(request, sessions, now, typed, notice=NO_ANSWER, status=503)
    if not suggestions:
        return _page(request, sessions, now, typed, notice=NOTHING_FOUND, status=422)
    with sessions.begin() as db:
        found = Draft(speech=speech, lines=[Line.suggested(each) for each in suggestions])
        return form_page(request, db, signed_in(request, db, now), now, found, None)


@router.post("/transcrever")
def transcribe(
    request: Request, sessions: Sessions, now: Now, recording: Annotated[bytes, Depends(_body)]
) -> Response:
    with sessions.begin() as db:
        signed_in(request, db, now)
    listener = request.app.state.listener
    if listener is None:
        raise HTTPException(404)
    try:
        _take(request, sessions, now, "recording")
        return JSONResponse({"text": listener.transcribe(recording)})
    except TooMany:
        return JSONResponse({"problem": NO_MORE}, status_code=429)
    except Unusable as unusable:
        return JSONResponse({"problem": UNUSABLE[unusable.problem]}, status_code=422)


def _take(request: Request, sessions: sessionmaker[Session], now: datetime, what: str) -> None:
    """Anyone can create an account, so there is also a limit for all of them together."""
    settings, day = request.app.state.settings, timedelta(days=1)
    with sessions.begin() as db:
        me = signed_in(request, db, now)
        limits.take(db, f"{what}:{me.id}", settings.drafts_per_account, day, now)
        limits.take(db, f"{what}:all", settings.drafts_in_all, day, now)


def _page(
    request: Request,
    sessions: sessionmaker[Session],
    now: datetime,
    speech: str = "",
    *,
    problem: str | None = None,
    notice: str | None = None,
    status: int = 200,
) -> Response:
    with sessions.begin() as db:
        me = signed_in(request, db, now)
        return panel(
            request,
            db,
            me,
            now,
            "talk.html",
            status=status,
            speech=speech,
            problem=problem,
            warning=notice,
            has_services=bool(catalog.list_services(db, me.id)),
            can_record=request.app.state.listener is not None,
            # Stops before the limit, because the recorder does not stop at an exact instant.
            seconds=LONGEST - 5,
        )
