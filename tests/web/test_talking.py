import re
from collections.abc import Callable
from html import unescape
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from buddi import catalog
from buddi.catalog import ServiceData
from buddi.listening import Problem, Unusable
from buddi.llm import InvalidAnswer, Unavailable
from buddi.web.app import BODY_LIMIT, RECORDING_LIMIT
from tests.factories import Model
from tests.web.conftest import Office

SPEECH = "Parede, 80 metros, e trocar a fechadura."
WALL = {"service": "S1", "quantity": 80, "quote": "Parede, 80 metros"}
LOCK = {"service": None, "quantity": None, "quote": "trocar a fechadura"}


def fields(page: str) -> dict[str, Any]:
    """What the browser would submit from the form of the page."""
    form = page[page.index('<form class="columns') :]
    found: dict[str, Any] = {}
    for name, value in re.findall(r'<input[^>]*? name="([^"]+)" value="([^"]*)"', form):
        found.setdefault(name, []).append(unescape(value))
    return found


def talk(office: Office, speech: str = SPEECH) -> Any:
    return office.browser.post("/orcamentos/falar", data={"speech": speech})


def test_a_speech_becomes_a_draft_with_the_prices_of_the_catalog(app: FastAPI, office: Office) -> None:
    app.state.llm = Model(WALL)

    page = talk(office).text

    assert "<mark>Parede, 80 metros</mark>, e trocar a fechadura." in page
    assert "R$\u00a02.400,00" in page
    assert 'class="reason"' not in page
    assert "ainda não tem orçamentos" in office.browser.get("/orcamentos").text

    saved = office.browser.post("/orcamentos/novo", data=fields(page) | {"customer_id": str(office.customer)})
    assert saved.headers["location"].endswith("?aviso=criado")


def test_an_item_in_doubt_waits_for_a_person(app: FastAPI, office: Office) -> None:
    app.state.llm = Model(WALL, LOCK)
    form = fields(talk(office).text) | {"customer_id": str(office.customer)}
    assert form["item_name"] == ["Pintura de parede", "Trocar a fechadura"]
    assert form["item_unit_price"] == ["R$\u00a030,00", ""]

    refused = office.browser.post("/orcamentos/novo", data=form)
    assert refused.status_code == 422
    assert "Não está no seu catálogo." in refused.text
    assert "1 item espera você e ainda não está no total." in refused.text
    assert "<mark>trocar a fechadura</mark>" in refused.text

    form |= {
        "item_unit": ["m²", "un"],
        "item_quantity": ["80", "1"],
        "item_unit_price": ["30,00", "150"],
    }
    resolved = office.browser.post("/orcamentos/novo", data=form | {"do": "total"}).text
    assert "Não está no seu catálogo." not in resolved
    assert "no total." not in resolved
    assert "R$\u00a02.550,00" in resolved
    assert office.browser.post("/orcamentos/novo", data=form).status_code == 303


def test_a_changed_doubt_is_refused(app: FastAPI, office: Office) -> None:
    app.state.llm = Model(LOCK)
    form = fields(talk(office).text)

    assert office.browser.post("/orcamentos/novo", data=form | {"item_doubt": ["other"]}).status_code == 400
    assert office.browser.post("/orcamentos/novo", data=form | {"item_doubt": ["", ""]}).status_code == 400


@pytest.mark.parametrize("error", [Unavailable("Claude Code took too long"), InvalidAnswer(SPEECH)])
def test_the_text_survives_a_failure_and_stays_out_of_the_log(
    app: FastAPI, office: Office, caplog: pytest.LogCaptureFixture, error: Exception
) -> None:
    class Broken:
        def ask(self, *_: object) -> Any:
            raise error

    app.state.llm = Broken()

    response = talk(office)

    assert response.status_code == 503
    assert SPEECH in response.text
    assert "não pôde ser montado agora" in response.text
    assert "No draft" in caplog.text
    assert "fechadura" not in caplog.text


@pytest.mark.parametrize("speech", ["", "  \n", "a" * 5001])
def test_does_not_call_the_model_without_a_speech(app: FastAPI, office: Office, speech: str) -> None:
    app.state.llm = model = Model(WALL)

    assert talk(office, speech).status_code == 422
    assert model.content == ""


def test_a_speech_without_services_keeps_the_text(office: Office) -> None:
    response = talk(office, "Bom dia, tudo bem?")

    assert response.status_code == 422
    assert "Bom dia, tudo bem?" in response.text
    assert "Nenhum serviço foi encontrado" in response.text


def test_the_model_receives_only_the_catalog_of_the_account(
    app: FastAPI, office: Office, new_office: Callable[[], Office], sessions: sessionmaker[Session]
) -> None:
    with sessions.begin() as db:
        catalog.add_service(
            db, new_office().id, ServiceData(name="Reboco", unit="m²", unit_price=4000, description="")
        )
    app.state.llm = model = Model(WALL)

    talk(office)

    assert "Pintura de parede" in model.content
    assert "Reboco" not in model.content


def test_no_transaction_is_open_while_the_model_works(
    app: FastAPI, office: Office, sessions: sessionmaker[Session]
) -> None:
    pool = sessions.kw["bind"].pool
    in_use = []

    class Watching(Model):
        def ask[T: BaseModel](self, answer: type[T], instructions: str, content: str) -> T:
            in_use.append(pool.checkedout())
            return super().ask(answer, instructions, content)

    app.state.llm = Watching(WALL)

    assert talk(office).status_code == 200
    assert in_use == [0]


def test_an_empty_catalog_asks_for_a_service_first(app: FastAPI, office: Office) -> None:
    app.state.llm = model = Model(WALL)
    office.browser.post(f"/servicos/{office.service}/apagar")

    assert "Cadastrar um serviço" in office.browser.get("/orcamentos/falar").text
    assert talk(office).status_code == 422
    assert model.content == ""


class Ear:
    def __init__(self, heard: str | Problem) -> None:
        self.heard = heard

    def transcribe(self, recording: bytes) -> str:
        assert recording == b"sound"
        if isinstance(self.heard, Problem):
            raise Unusable(self.heard)
        return self.heard


def test_a_recording_becomes_text(app: FastAPI, office: Office) -> None:
    app.state.listener = Ear(SPEECH)

    assert office.browser.post("/orcamentos/transcrever", content=b"sound").json() == {"text": SPEECH}


@pytest.mark.parametrize("problem", list(Problem))
def test_a_bad_recording_has_a_reason(app: FastAPI, office: Office, problem: Problem) -> None:
    app.state.listener = Ear(problem)

    response = office.browser.post("/orcamentos/transcrever", content=b"sound")

    assert response.status_code == 422
    assert response.json()["problem"].endswith(".")


def test_recording_is_offered_only_when_it_works(app: FastAPI, office: Office) -> None:
    assert "data-record" not in office.browser.get("/orcamentos/falar").text
    assert office.browser.post("/orcamentos/transcrever", content=b"sound").status_code == 404

    app.state.listener = Ear(SPEECH)
    assert "data-record" in office.browser.get("/orcamentos/falar").text


def test_only_a_recording_can_be_large(visitor: TestClient) -> None:
    def status(path: str, size: int) -> int:
        return visitor.post(path, content=b"a" * size).status_code

    assert status("/orcamentos/transcrever", BODY_LIMIT + 1) == 303
    assert status("/orcamentos/transcrever", RECORDING_LIMIT + 1) == 413
    assert status("/orcamentos/falar", BODY_LIMIT + 1) == 413


def test_the_model_is_not_called_after_the_limit_of_the_account(
    app: FastAPI, office: Office, new_office: Callable[[], Office]
) -> None:
    app.state.llm = model = Model(WALL)
    app.state.settings.drafts_per_account = 1
    assert talk(office).status_code == 200
    model.content = ""

    refused = talk(office)

    assert refused.status_code == 429
    assert SPEECH in refused.text
    assert model.content == ""
    assert talk(new_office()).status_code == 200


def test_there_is_a_limit_for_all_accounts_together(
    app: FastAPI, office: Office, new_office: Callable[[], Office]
) -> None:
    app.state.llm = Model(WALL)
    app.state.settings.drafts_in_all = 1

    assert talk(office).status_code == 200
    assert talk(new_office()).status_code == 429


def test_recordings_have_a_limit_too(app: FastAPI, office: Office) -> None:
    app.state.listener = Ear(SPEECH)
    app.state.settings.drafts_per_account = 1
    office.browser.post("/orcamentos/transcrever", content=b"sound")

    refused = office.browser.post("/orcamentos/transcrever", content=b"sound")

    assert (refused.status_code, "problem" in refused.json()) == (429, True)
