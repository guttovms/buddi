import re
from collections.abc import Callable
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from tests.web.conftest import Office


def filled(office: Office, **changes: Any) -> dict[str, Any]:
    return {
        "customer_id": str(office.customer),
        "item_name": ["Pintura", "Massa"],
        "item_description": ["", ""],
        "item_unit": ["m²", "m²"],
        "item_quantity": ["80", "12,5"],
        "item_unit_price": ["30,00", "R$ 19,99"],
        "payment_terms": "Metade na entrada",
        "notes": "",
        "valid_days": "10",
    } | changes


def created(office: Office, **changes: Any) -> str:
    response = office.browser.post("/orcamentos/novo", data=filled(office, **changes))
    assert response.status_code == 303, response.text
    return response.headers["location"].partition("?")[0]


def test_creates_a_quote(office: Office) -> None:
    page = office.browser.get(created(office)).text

    assert "Orçamento 1" in page
    assert "R$\u00a02.649,88" in page
    assert "Metade na entrada" in page
    assert "Gerar link" in page


def test_items_change_without_saving(office: Office) -> None:
    add = filled(office, do="add", service_id=str(office.service))
    page = office.browser.post("/orcamentos/novo", data=add)
    assert page.status_code == 200
    assert re.findall(r'name="item_name" value="([^"]*)"', page.text) == [
        "Pintura",
        "Massa",
        "Pintura de parede",
    ]
    assert "Metade na entrada" in page.text

    page = office.browser.post("/orcamentos/novo", data=filled(office, do="remove:0"))
    assert re.findall(r'name="item_name" value="([^"]*)"', page.text) == ["Massa"]
    assert "R$\u00a0249,88" in page.text

    assert "ainda não tem orçamentos" in office.browser.get("/orcamentos").text


def test_a_new_item_is_not_an_error_yet(office: Office) -> None:
    form = filled(office, customer_id="", valid_days="", do="add", service_id=str(office.service))

    page = office.browser.post("/orcamentos/novo", data=form).text

    assert "aria-invalid" not in page
    assert 'class="reason"' not in page
    assert "built-in" not in page


def test_an_empty_number_is_missing_and_not_wrong(office: Office) -> None:
    page = office.browser.post("/orcamentos/novo", data=filled(office, item_quantity=["", "1"])).text

    assert "Preencha este campo." in page
    assert "Corrija os itens marcados." in page
    assert "Escreva um número" not in page


def test_the_first_button_saves_because_enter_presses_it(office: Office) -> None:
    page = office.browser.post("/orcamentos/novo", data=filled(office, do="blank")).text
    form = page[page.index('<form class="columns"') :]

    first = re.search(r"<button[^>]*>", form)
    assert first
    assert 'value="save"' in first[0]


def test_wrong_items_come_back_marked(office: Office) -> None:
    response = office.browser.post(
        "/orcamentos/novo", data=filled(office, item_quantity=["muito", "0"], valid_days="0")
    )

    assert response.status_code == 422
    assert 'value="muito"' in response.text
    assert "Escreva um número, como 12,50." in response.text
    assert response.text.count("Use um número maior que zero.") == 2
    assert "ainda não tem orçamentos" in office.browser.get("/orcamentos").text


def test_blank_items_are_ignored(office: Office) -> None:
    blank = {f"item_{name}": ["", " "] for name in ("name", "description", "unit", "quantity", "unit_price")}

    assert "Adicione ao menos um item" in office.browser.get(created(office, **blank)).text


def test_a_new_customer_is_created_with_the_quote(office: Office) -> None:
    new = {"customer_id": "", "new_name": "Bia Souza", "new_phone": "(48) 98888-0000"}

    office.browser.post("/orcamentos/novo", data=filled(office, **new, valid_days="abc"))
    assert "Bia Souza" not in office.browser.get("/clientes").text

    assert "Bia Souza" in office.browser.get(created(office, **new)).text
    assert office.browser.get("/clientes").text.count("Bia Souza") == 1


def test_sends_and_shares(office: Office) -> None:
    url = created(office)

    assert office.browser.post(f"{url}/enviar").headers["location"] == f"{url}?aviso=link"

    page = office.browser.get(f"{url}?aviso=link").text
    assert "Link gerado. Agora envie para o cliente." in page
    assert "https://wa.me/5548999990000?text=Ol%C3%A1%2C%20Rafael" in page
    assert re.search(r'value="https://buddi\.example/o/[\w-]{43}"', page)
    assert "até 07/01/2027" in page
    assert office.browser.get(f"{url}/editar").status_code == 303


def test_an_empty_quote_does_not_get_a_link(office: Office) -> None:
    blank: dict[str, list[str]] = {
        f"item_{name}": [] for name in ("name", "description", "unit", "quantity", "unit_price")
    }
    url = created(office, **blank)

    assert office.browser.post(f"{url}/enviar").headers["location"] == f"{url}?aviso=vazio"


def test_an_old_page_does_not_undo_an_approval(office: Office, visitor: TestClient) -> None:
    quote_id, code = office.sent()
    visitor.post(f"/o/{code}/aprovar", data={"versao": "1"})

    response = office.browser.post(f"/orcamentos/{quote_id}/revisar", data={"seen": "sent"})

    assert response.headers["location"].endswith("?aviso=mudou")
    assert "O cliente aprovou" in office.browser.get(f"/orcamentos/{quote_id}").text


def test_an_old_version_stays_readable(office: Office) -> None:
    quote_id, _ = office.sent()
    url = f"/orcamentos/{quote_id}"
    office.browser.post(f"{url}/revisar", data={"seen": "sent"})
    office.browser.post(f"{url}/editar", data=filled(office))

    assert "R$\u00a02.649,88" in office.browser.get(url).text
    old = office.browser.get(f"{url}?versao=1").text
    assert "R$\u00a02.400,00" in old
    assert "Você está vendo uma versão antiga" in old
    assert office.browser.get(f"{url}?versao=3").status_code == 404


def test_the_lists_have_counters(office: Office) -> None:
    office.draft()
    office.sent()

    page = office.browser.get("/orcamentos?situacao=esperando").text
    assert "Nº 2, Pintura de parede" in page
    assert "Nº 1," not in page
    assert office.browser.get("/orcamentos?situacao=outra").status_code == 404


@pytest.mark.parametrize("path", ["", "/editar"])
def test_what_belongs_to_another_account_is_not_found(
    office: Office, new_office: Callable[[], Office], path: str
) -> None:
    other = new_office()
    quote_id: UUID = other.draft()

    assert office.browser.get(f"/orcamentos/{quote_id}{path}").status_code == 404
    for action in ("editar", "enviar", "revisar", "apagar"):
        data = filled(office, seen="draft")
        assert office.browser.post(f"/orcamentos/{quote_id}/{action}", data=data).status_code == 404
    assert other.browser.get(f"/orcamentos/{quote_id}{path}").status_code == 200


def test_the_form_refuses_a_service_and_a_customer_of_another_account(
    office: Office, new_office: Callable[[], Office]
) -> None:
    other = new_office()

    add = filled(office, do="add", service_id=str(other.service))
    assert office.browser.post("/orcamentos/novo", data=add).status_code == 404
    taken = filled(office, customer_id=str(other.customer))
    assert office.browser.post("/orcamentos/novo", data=taken).status_code == 404
