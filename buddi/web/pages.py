from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import Request, Response
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from buddi import quotes
from buddi.core import brazil
from buddi.core.status import Situation
from buddi.models import Account

SLUGS = {
    Situation.DRAFT: "rascunhos",
    Situation.SENT: "esperando",
    Situation.EXPIRED: "vencidos",
    Situation.APPROVED: "aprovados",
    Situation.DECLINED: "recusados",
}
NOTICES = {
    "salvo": "Alterações salvas.",
    "criado": "Orçamento salvo como rascunho.",
    "link": "Link gerado. Agora envie para o cliente.",
    "revisao": "Versão nova aberta. O link do cliente fica sem valores até você gerar de novo.",
    "apagado": "Apagado.",
    "mudou": "O orçamento mudou antes da sua ação, e ela não foi aplicada. Veja a situação atual.",
    "vazio": "Adicione ao menos um item antes de gerar o link.",
}

_templates = Jinja2Templates(Path(__file__).parent / "templates")
_templates.env.trim_blocks = True
_templates.env.lstrip_blocks = True
_templates.env.filters |= {
    "money": brazil.money,
    "number": brazil.number,
    "day": brazil.day,
    "moment": brazil.moment,
    "last_day": lambda end: brazil.day(end - timedelta(microseconds=1)),
}
_templates.env.globals |= {"Situation": Situation, "slugs": SLUGS}


def render(request: Request, name: str, *, status: int = 200, **context: Any) -> Response:
    return _templates.TemplateResponse(request, name, context, status_code=status)


def panel(
    request: Request,
    db: Session,
    me: Account,
    now: datetime,
    name: str,
    *,
    status: int = 200,
    **context: Any,
) -> Response:
    context |= {
        "me": me,
        "overview": quotes.overview(db, me.id, now),
        "notice": NOTICES.get(request.query_params.get("aviso", "")),
    }
    return render(request, name, status=status, **context)


def redirect(path: str) -> Response:
    return RedirectResponse(path, status_code=303)
