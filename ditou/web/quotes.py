from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Self
from urllib.parse import quote as escape
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session
from starlette.datastructures import FormData

from ditou import catalog, quotes
from ditou.catalog import CustomerData
from ditou.core.brazil import money, number, whatsapp_number
from ditou.core.money import line_total
from ditou.core.speech import Doubt
from ditou.core.status import NotAllowed, Status
from ditou.drafting import Suggestion, around
from ditou.errors import NotFound, Reason, Refused
from ditou.models import Account, Quote
from ditou.quotes import QuoteData
from ditou.web.deps import Db, Form, Me, Now
from ditou.web.forms import Invalid, ItemForm, Problems, read
from ditou.web.pages import SLUGS, panel, redirect

router = APIRouter(prefix="/orcamentos")

ITEM_FIELDS = ("name", "description", "unit", "quantity", "unit_price")
SITUATIONS = {slug: situation for situation, slug in SLUGS.items()}
DOUBTS = {
    Doubt.NOT_SAID: "Este trecho não está na sua fala. Confira o item ou remova.",
    Doubt.UNKNOWN_SERVICE: "Não está no seu catálogo. Complete o item ou remova.",
    Doubt.NOT_IN_CATALOG: "Não está no seu catálogo. Complete o item ou remova.",
    Doubt.NO_QUANTITY: "A quantidade não foi dita.",
    Doubt.OTHER_QUANTITY: "A quantidade encontrada não está neste trecho. Escreva a certa.",
}


@dataclass
class Line:
    values: dict[str, str]
    problems: Problems = field(default_factory=dict)
    total: int | None = None
    quote: str = ""
    doubt: str = ""

    @staticmethod
    def suggested(item: Suggestion) -> Line:
        line = _line(item.name, item.description, item.unit, item.unit_price, item.quantity)
        line.quote, line.doubt = item.quote, item.doubt or ""
        return line

    @property
    def reason(self) -> str | None:
        """Why the item waits for a person. It goes away when nothing is missing."""
        return DOUBTS[Doubt(self.doubt)] if self.doubt and self.total is None else None

    @property
    def blank(self) -> bool:
        return not any(value.strip() for value in self.values.values())


@dataclass
class Draft:
    """The quote form as typed, so that it can go back to the page with whatever is wrong in it."""

    speech: str = ""
    customer_id: str = ""
    new_name: str = ""
    new_phone: str = ""
    payment_terms: str = ""
    notes: str = ""
    valid_days: str = "30"
    lines: list[Line] = field(default_factory=list)
    problems: Problems = field(default_factory=dict)

    @classmethod
    def typed(cls, form: FormData) -> Self:
        columns = [[str(value) for value in form.getlist(f"item_{name}")] for name in ITEM_FIELDS]
        quotes = [str(value) for value in form.getlist("item_quote")]
        doubts = [str(value) for value in form.getlist("item_doubt")]
        if not quotes and not doubts:
            quotes = doubts = [""] * len(columns[0])
        if len({len(column) for column in (*columns, quotes, doubts)}) != 1 or set(doubts) - {"", *Doubt}:
            raise HTTPException(400)

        def text(name: str) -> str:
            return str(form.get(name, ""))

        return cls(
            customer_id=text("customer_id"),
            new_name=text("new_name"),
            new_phone=text("new_phone"),
            payment_terms=text("payment_terms"),
            notes=text("notes"),
            valid_days=text("valid_days"),
            lines=[
                Line(dict(zip(ITEM_FIELDS, row, strict=True)), quote=quote, doubt=doubt)
                for *row, quote, doubt in zip(*columns, quotes, doubts, strict=True)
            ],
            speech=text("speech"),
        )

    @classmethod
    def saved(cls, quote: Quote) -> Self:
        current = quote.current
        return cls(
            customer_id=str(quote.customer_id),
            payment_terms=current.payment_terms,
            notes=current.notes,
            valid_days=str(current.valid_days),
            lines=[
                _line(item.name, item.description, item.unit, item.unit_price, item.quantity)
                for item in current.items
            ],
        )

    @property
    def waiting(self) -> int:
        return sum(line.reason is not None for line in self.lines)

    @property
    def passages(self) -> list[tuple[int, tuple[str, str, str]]]:
        """The speech once for each item, split where the item was found."""
        found = ((index, around(self.speech, line.quote)) for index, line in enumerate(self.lines))
        return [(index, parts) for index, parts in found if parts]

    @property
    def total(self) -> int:
        return sum(line.total or 0 for line in self.lines)

    def calculate(self, *, mark: bool = False) -> list[ItemForm]:
        """Fills the totals, and marks what is wrong only when the person tries to save."""
        items = []
        for line in self.lines:
            if line.blank:
                continue
            try:
                item = read(ItemForm, line.values)
            except Invalid as invalid:
                if mark:
                    line.problems = invalid.problems
            else:
                line.total = line_total(item.quantity, item.unit_price)
                items.append(item)
        return items


@router.get("")
def index(
    request: Request,
    db: Db,
    me: Me,
    now: Now,
    slug: Annotated[str | None, Query(alias="situacao")] = None,
    page: Annotated[int, Query(alias="pagina", ge=1, le=10_000)] = 1,
) -> Response:
    if slug is not None and slug not in SITUATIONS:
        raise NotFound
    wanted = SITUATIONS[slug] if slug else None
    found = quotes.list_quotes(db, me.id, wanted, now, page)
    return panel(request, db, me, now, "quotes.html", page=found, number=page, wanted=wanted, slug=slug)


@router.get("/novo")
def new(request: Request, db: Db, me: Me, now: Now) -> Response:
    return form_page(request, db, me, now, Draft(), None)


@router.post("/novo")
def create(request: Request, db: Db, me: Me, now: Now, form: Form) -> Response:
    def save(data: QuoteData) -> str:
        return f"/orcamentos/{quotes.create(db, me.id, data, now).id}?aviso=criado"

    return _submit(request, db, me, now, form, None, save)


@router.get("/{quote_id}")
def show(
    request: Request,
    db: Db,
    me: Me,
    now: Now,
    quote_id: UUID,
    version: Annotated[int | None, Query(alias="versao")] = None,
) -> Response:
    quote = quotes.read(db, me.id, quote_id)
    shown = next((v for v in quote.versions if v.number == (version or quote.version)), None)
    if shown is None:
        raise NotFound
    link = f"{request.app.state.settings.public_url.rstrip('/')}/o/{quote.link_code}"
    message = f"Olá, {quote.customer.name}! Aqui está o orçamento da {me.business_name}: {link}"
    context: dict[str, Any] = {
        "quote": quote,
        "shown": shown,
        "situation": quotes.situation(quote, now),
        "link": link,
        "whatsapp": f"https://wa.me/{whatsapp_number(quote.customer.phone) or ''}?text={escape(message)}",
    }
    return panel(request, db, me, now, "quote.html", **context)


@router.get("/{quote_id}/editar")
def edit_page(request: Request, db: Db, me: Me, now: Now, quote_id: UUID) -> Response:
    quote = quotes.read(db, me.id, quote_id)
    if quote.status is not Status.DRAFT:
        return redirect(f"/orcamentos/{quote_id}?aviso=mudou")
    return form_page(request, db, me, now, Draft.saved(quote), quote)


@router.post("/{quote_id}/editar")
def edit(request: Request, db: Db, me: Me, now: Now, quote_id: UUID, form: Form) -> Response:
    def save(data: QuoteData) -> str:
        quotes.edit(db, me.id, quote_id, data)
        return f"/orcamentos/{quote_id}?aviso=salvo"

    return _submit(request, db, me, now, form, quotes.read(db, me.id, quote_id), save)


@router.post("/{quote_id}/enviar")
def send(db: Db, me: Me, now: Now, quote_id: UUID) -> Response:
    return _act(quote_id, "link", lambda: quotes.send(db, me.id, quote_id, now))


@router.post("/{quote_id}/revisar")
def revise(db: Db, me: Me, now: Now, quote_id: UUID, form: Form) -> Response:
    try:
        seen = Status(str(form.get("seen")))
    except ValueError:
        raise HTTPException(400) from None
    return _act(quote_id, "revisao", lambda: quotes.revise(db, me.id, quote_id, seen, now))


@router.post("/{quote_id}/apagar")
def delete(db: Db, me: Me, quote_id: UUID) -> Response:
    try:
        quotes.delete(db, me.id, quote_id)
    except Refused:
        return redirect(f"/orcamentos/{quote_id}?aviso=mudou")
    return redirect("/orcamentos?aviso=apagado")


def _act(quote_id: UUID, notice: str, action: Callable[[], object]) -> Response:
    try:
        action()
    except Refused as refused:
        notice = "vazio" if refused.reason is Reason.EMPTY else "mudou"
    except NotAllowed:
        notice = "mudou"
    return redirect(f"/orcamentos/{quote_id}?aviso={notice}")


def _submit(
    request: Request,
    db: Session,
    me: Account,
    now: datetime,
    form: FormData,
    quote: Quote | None,
    save: Callable[[QuoteData], str],
) -> Response:
    draft = Draft.typed(form)
    action, _, position = str(form.get("do", "save")).partition(":")
    if action != "save":
        _rearrange(db, me.id, draft, action, position, str(form.get("service_id", "")))
        return form_page(request, db, me, now, draft, quote)
    data = _read(db, me.id, draft)
    if data is None:
        return form_page(request, db, me, now, draft, quote, status=422)
    try:
        return redirect(save(data))
    except Refused:
        if quote is None:
            raise
        return redirect(f"/orcamentos/{quote.id}?aviso=mudou")


def _rearrange(
    db: Session, account_id: UUID, draft: Draft, action: str, position: str, service_id: str
) -> None:
    match action:
        case "add" if service_id:
            try:
                service = catalog.read_service(db, account_id, UUID(service_id))
            except ValueError:
                raise HTTPException(400) from None
            draft.lines.append(_line(service.name, service.description, service.unit, service.unit_price))
        case "blank":
            draft.lines.append(Line(dict.fromkeys(ITEM_FIELDS, "")))
        case "remove" if position.isdecimal() and int(position) < len(draft.lines):
            del draft.lines[int(position)]


def _read(db: Session, account_id: UUID, draft: Draft) -> QuoteData | None:
    items = draft.calculate(mark=True)
    if any(line.problems for line in draft.lines):
        draft.problems["items"] = "Corrija os itens marcados."
    new = None
    if not draft.customer_id:
        try:
            new = read(CustomerData, {"name": draft.new_name, "phone": draft.new_phone})
        except Invalid as invalid:
            draft.problems |= {f"new_{name}": problem for name, problem in invalid.problems.items()}
    values = {
        # A new customer is only created when everything else is right.
        "customer_id": draft.customer_id or UUID(int=0),
        "items": [item.model_dump() for item in items],
        "payment_terms": draft.payment_terms,
        "notes": draft.notes,
        "valid_days": draft.valid_days,
    }
    try:
        data = read(QuoteData, values)
    except Invalid as invalid:
        draft.problems |= invalid.problems
        return None
    if draft.problems:
        return None
    if new is not None:
        data.customer_id = catalog.add_customer(db, account_id, new).id
    return data


def form_page(
    request: Request,
    db: Session,
    me: Account,
    now: datetime,
    draft: Draft,
    quote: Quote | None,
    status: int = 200,
) -> Response:
    draft.calculate()
    context: dict[str, Any] = {
        "draft": draft,
        "quote": quote,
        "customers": catalog.list_customers(db, me.id),
        "services": catalog.list_services(db, me.id),
        "action": f"/orcamentos/{quote.id}/editar" if quote else "/orcamentos/novo",
    }
    return panel(request, db, me, now, "quote_form.html", status=status, **context)


def _line(
    name: str, description: str, unit: str, unit_price: int | None, quantity: Decimal | None = None
) -> Line:
    shown = number(quantity) if quantity is not None else ""
    price = money(unit_price) if unit_price is not None else ""
    values = (name, description, unit, shown, price)
    return Line(dict(zip(ITEM_FIELDS, values, strict=True)))
