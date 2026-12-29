from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid7

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from ditou import catalog, quotes
from ditou.catalog import CustomerData
from ditou.core.status import Actor, NotAllowed, Situation, Status
from ditou.errors import NotFound, Reason, Refused
from ditou.models import Quote
from ditou.quotes import ItemData, QuoteData
from tests.factories import new_account

NOW = datetime(2026, 12, 28, 15, 0, tzinfo=UTC)
PAINTING = ItemData(name="Pintura de parede", unit="m²", quantity=Decimal(80), unit_price=3000)
PUTTY = ItemData(name="Massa corrida", unit="m²", quantity=Decimal("12.5"), unit_price=1999)


@pytest.fixture
def account_id(db: Session) -> UUID:
    return new_account(db).id


@pytest.fixture
def data(db: Session, account_id: UUID) -> QuoteData:
    customer = catalog.add_customer(db, account_id, CustomerData(name="Rafael"))
    return QuoteData(customer_id=customer.id, items=[PAINTING, PUTTY], valid_days=10)


@pytest.fixture
def sent(db: Session, account_id: UUID, data: QuoteData) -> Quote:
    quote = quotes.create(db, account_id, data, NOW)
    quotes.send(db, account_id, quote.id, NOW)
    return quote


def code(quote: Quote) -> str:
    assert quote.link_code
    return quote.link_code


def test_the_server_calculates_the_totals(db: Session, account_id: UUID, data: QuoteData) -> None:
    quote = quotes.create(db, account_id, data, NOW)

    assert quote.status is Status.DRAFT
    assert [item.total for item in quote.current.items] == [240000, 24988]
    assert quote.current.total == 264988


def test_numbers_start_at_one_in_each_account(db: Session, account_id: UUID, data: QuoteData) -> None:
    other = new_account(db).id
    customer = catalog.add_customer(db, other, CustomerData(name="Bia"))

    assert [quotes.create(db, account_id, data, NOW).number for _ in range(2)] == [1, 2]
    assert quotes.create(db, other, data.model_copy(update={"customer_id": customer.id}), NOW).number == 1


def test_editing_a_draft_replaces_its_items(db: Session, account_id: UUID, data: QuoteData) -> None:
    quote = quotes.create(db, account_id, data, NOW)

    quotes.edit(db, account_id, quote.id, data.model_copy(update={"items": [PUTTY], "notes": "Sem teto"}))
    db.expire_all()

    current = quotes.read(db, account_id, quote.id).current
    assert ([i.name for i in current.items], current.total, current.notes) == (
        ["Massa corrida"],
        24988,
        "Sem teto",
    )


def test_sending_starts_the_validity_and_creates_the_link(
    db: Session, account_id: UUID, data: QuoteData
) -> None:
    quote = quotes.create(db, account_id, data, NOW)
    assert quote.link_code is None

    quotes.send(db, account_id, quote.id, NOW)

    assert quote.status is Status.SENT
    assert quote.current.expires_at == datetime(2027, 1, 8, 3, 0, tzinfo=UTC)
    assert len(code(quote)) >= 43


def test_an_empty_quote_is_not_sent(db: Session, account_id: UUID, data: QuoteData) -> None:
    quote = quotes.create(db, account_id, data.model_copy(update={"items": []}), NOW)

    with pytest.raises(Refused, match=Reason.EMPTY):
        quotes.send(db, account_id, quote.id, NOW)


def test_a_sent_quote_is_not_edited_or_deleted(
    db: Session, account_id: UUID, data: QuoteData, sent: Quote
) -> None:
    with pytest.raises(Refused, match=Reason.NOT_DRAFT):
        quotes.edit(db, account_id, sent.id, data)
    with pytest.raises(Refused, match=Reason.ALREADY_SENT):
        quotes.delete(db, account_id, sent.id)


def test_a_draft_that_was_never_sent_can_be_deleted(db: Session, account_id: UUID, data: QuoteData) -> None:
    quote = quotes.create(db, account_id, data, NOW)

    quotes.delete(db, account_id, quote.id)

    with pytest.raises(NotFound):
        quotes.read(db, account_id, quote.id)


def test_revising_keeps_the_version_that_was_sent(
    db: Session, account_id: UUID, data: QuoteData, sent: Quote
) -> None:
    quotes.revise(db, account_id, sent.id, Status.SENT, NOW)
    quotes.edit(db, account_id, sent.id, data.model_copy(update={"items": [PUTTY]}))
    db.expire_all()

    first, second = quotes.read(db, account_id, sent.id).versions
    assert (first.total, len(first.items), first.sent_at) == (264988, 2, NOW)
    assert (second.total, len(second.items), second.sent_at) == (24988, 1, None)


def test_a_revision_starts_as_a_copy_and_is_not_deleted(db: Session, account_id: UUID, sent: Quote) -> None:
    quotes.revise(db, account_id, sent.id, Status.SENT, NOW)

    assert [i.name for i in sent.current.items] == ["Pintura de parede", "Massa corrida"]
    with pytest.raises(Refused, match=Reason.ALREADY_SENT):
        quotes.delete(db, account_id, sent.id)


def test_a_revision_keeps_the_customer_because_the_link_is_the_same(
    db: Session, account_id: UUID, data: QuoteData, sent: Quote
) -> None:
    other = catalog.add_customer(db, account_id, CustomerData(name="Bia"))
    quotes.revise(db, account_id, sent.id, Status.SENT, NOW)

    with pytest.raises(Refused, match=Reason.CUSTOMER_FIXED):
        quotes.edit(db, account_id, sent.id, data.model_copy(update={"customer_id": other.id}))


def test_an_old_page_does_not_undo_an_approval(db: Session, account_id: UUID, sent: Quote) -> None:
    quotes.answer(db, code(sent), version=1, approve=True, now=NOW)

    with pytest.raises(Refused, match=Reason.CHANGED):
        quotes.revise(db, account_id, sent.id, Status.SENT, NOW)
    assert sent.status is Status.APPROVED


def test_a_draft_is_not_revised(db: Session, account_id: UUID, data: QuoteData) -> None:
    quote = quotes.create(db, account_id, data, NOW)

    with pytest.raises(NotAllowed):
        quotes.revise(db, account_id, quote.id, Status.DRAFT, NOW)


@pytest.mark.parametrize(("approve", "status"), [(True, Status.APPROVED), (False, Status.DECLINED)])
def test_the_customer_answers_once(db: Session, sent: Quote, approve: bool, status: Status) -> None:
    for _ in range(2):
        quotes.answer(db, code(sent), version=1, approve=approve, now=NOW)

    assert sent.status is status
    assert [(e.before, e.after, e.actor) for e in sent.events] == [
        (None, Status.DRAFT, Actor.ACCOUNT),
        (Status.DRAFT, Status.SENT, Actor.ACCOUNT),
        (Status.SENT, status, Actor.CUSTOMER),
    ]


def test_the_first_answer_stays(db: Session, sent: Quote) -> None:
    quotes.answer(db, code(sent), version=1, approve=False, now=NOW)

    with pytest.raises(Refused, match=Reason.CHANGED):
        quotes.answer(db, code(sent), version=1, approve=True, now=NOW)


def test_approval_is_only_for_the_version_on_the_page(db: Session, account_id: UUID, sent: Quote) -> None:
    quotes.revise(db, account_id, sent.id, Status.SENT, NOW)
    with pytest.raises(Refused, match=Reason.CHANGED):
        quotes.answer(db, code(sent), version=1, approve=True, now=NOW)

    quotes.send(db, account_id, sent.id, NOW)
    with pytest.raises(Refused, match=Reason.CHANGED):
        quotes.answer(db, code(sent), version=1, approve=True, now=NOW)

    quotes.answer(db, code(sent), version=2, approve=True, now=NOW)
    assert sent.status is Status.APPROVED


def test_an_expired_quote_is_not_approved(db: Session, sent: Quote) -> None:
    end = sent.current.expires_at
    assert end

    assert quotes.situation(sent, end - timedelta(seconds=1)) is Situation.SENT
    assert quotes.situation(sent, end) is Situation.EXPIRED
    with pytest.raises(Refused, match=Reason.CHANGED):
        quotes.answer(db, code(sent), version=1, approve=True, now=end)

    quotes.answer(db, code(sent), version=1, approve=True, now=end - timedelta(seconds=1))
    assert quotes.situation(sent, end) is Situation.APPROVED


def test_the_customer_does_not_see_values_during_a_revision(
    db: Session, account_id: UUID, sent: Quote
) -> None:
    before = quotes.customer_view(db, code(sent), NOW)
    assert before.version
    assert (before.business_name, before.version.total, before.situation) == (
        "Silva Pinturas",
        264988,
        Situation.SENT,
    )

    quotes.revise(db, account_id, sent.id, Status.SENT, NOW)

    during = quotes.customer_view(db, code(sent), NOW)
    assert (during.version, during.situation) == (None, Situation.DRAFT)


def test_opening_the_link_changes_nothing(db: Session, sent: Quote) -> None:
    quotes.customer_view(db, code(sent), NOW)

    assert not db.dirty
    assert len(sent.events) == 2


@pytest.mark.usefixtures("sent")
def test_an_invented_code_opens_nothing(db: Session) -> None:
    with pytest.raises(NotFound):
        quotes.customer_view(db, "invented", NOW)
    with pytest.raises(NotFound):
        quotes.answer(db, str(uuid7()), version=1, approve=True, now=NOW)


@pytest.mark.parametrize("wrong", [{"quantity": 0}, {"quantity": "1.005"}, {"quantity": 10**6}, {"name": ""}])
def test_refuses_an_invalid_item(wrong: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ItemData.model_validate(PAINTING.model_dump() | wrong)
