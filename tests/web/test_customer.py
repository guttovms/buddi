from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ditou.web.deps import clock
from tests.web.conftest import NOW, Office


def test_the_customer_approves(office: Office, visitor: TestClient) -> None:
    quote_id, code = office.sent()
    page = visitor.get(f"/o/{code}")
    assert "Rafael, aqui está seu orçamento" in page.text
    assert "R$\u00a02.400,00" in page.text
    assert "noindex" in page.headers["x-robots-tag"]

    for _ in range(2):
        answer = visitor.post(f"/o/{code}/aprovar", data={"versao": "1"})
        assert answer.headers["location"] == f"/o/{code}"

    page = visitor.get(f"/o/{code}")
    assert "Orçamento aprovado" in page.text
    assert "Aprovar orçamento" not in page.text
    assert office.browser.get(f"/orcamentos/{quote_id}").text.count("<small>Cliente") == 1


def test_declining_takes_two_screens(office: Office, visitor: TestClient) -> None:
    _, code = office.sent()

    assert "Recusar o orçamento?" in visitor.get(f"/o/{code}/recusar?versao=1").text
    assert "aqui está seu orçamento" in visitor.get(f"/o/{code}").text

    visitor.post(f"/o/{code}/recusar", data={"versao": "1"})
    assert "Orçamento recusado" in visitor.get(f"/o/{code}").text
    assert visitor.get(f"/o/{code}/recusar?versao=1").status_code == 303


def test_values_disappear_during_a_revision(office: Office, visitor: TestClient) -> None:
    quote_id, code = office.sent()
    office.browser.post(f"/orcamentos/{quote_id}/revisar", data={"seen": "sent"})

    page = visitor.get(f"/o/{code}").text
    assert "está sendo revisto" in page
    assert "R$" not in page

    late = visitor.post(f"/o/{code}/aprovar", data={"versao": "1"})
    assert late.status_code == 409
    assert "ela não foi registrada" in late.text


def test_an_expired_quote_explains_itself(app: FastAPI, office: Office, visitor: TestClient) -> None:
    _, code = office.sent()
    app.dependency_overrides[clock] = lambda: NOW + timedelta(days=60)

    page = visitor.post(f"/o/{code}/aprovar", data={"versao": "1"})

    assert page.status_code == 409
    assert "Este orçamento venceu" in page.text
    assert "Aprovar orçamento" not in page.text


@pytest.mark.parametrize("path", ["", "/logo", "/recusar?versao=1"])
def test_an_invented_link_is_not_found(visitor: TestClient, path: str) -> None:
    assert visitor.get(f"/o/invented{path}").status_code == 404


def test_the_logo_follows_the_link(office: Office, visitor: TestClient) -> None:
    _, code = office.sent()
    assert visitor.get(f"/o/{code}/logo").status_code == 404
    assert "<img" not in visitor.get(f"/o/{code}").text

    content = b"\x89PNG\r\n\x1a\n" + b"0" * 20
    office.browser.post("/negocio/logo", files={"logo": ("logo.png", content)})

    assert "<img" in visitor.get(f"/o/{code}").text
    assert visitor.get(f"/o/{code}/logo").content == content
