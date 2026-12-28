import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from buddi.accounts import SESSION_LENGTH
from buddi.web.app import BODY_LIMIT
from buddi.web.deps import clock
from tests.web.conftest import NOW, Office

PUBLIC = {
    "/",
    "/entrar",
    "/criar-conta",
    "/sair",
    "/o/{code}",
    "/o/{code}/logo",
    "/o/{code}/aprovar",
    "/o/{code}/recusar",
}


def operations(app: FastAPI) -> list[tuple[str, str]]:
    return [
        (method, context.path)
        for context in iter_route_contexts(app.routes)
        for method in (context.methods or set()) - {"HEAD"}
        if context.path
    ]


def test_every_private_page_asks_for_login(app: FastAPI, visitor: TestClient) -> None:
    private = [(method, path) for method, path in operations(app) if path not in PUBLIC]
    assert len(private) > 20

    for method, path in private:
        url = re.sub(r"{\w+}", "019b0000-0000-7000-8000-000000000000", path)
        response = visitor.request(method, url, files={"logo": b""} if path.endswith("/logo") else None)
        assert (path, response.status_code, response.headers.get("location")) == (path, 303, "/entrar")


@pytest.mark.parametrize(
    "headers",
    [{"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}, {"Origin": "https://evil.example"}],
)
def test_refuses_forms_of_other_sites(office: Office, headers: dict[str, str]) -> None:
    form = {"name": "Massa", "unit": "m²", "unit_price": "20"}

    assert office.browser.post("/servicos/novo", data=form, headers=headers).status_code == 403
    assert "Massa" not in office.browser.get("/servicos").text


@pytest.mark.parametrize("headers", [{"Sec-Fetch-Site": "same-origin"}, {"Origin": "http://testserver"}])
def test_accepts_its_own_forms(office: Office, headers: dict[str, str]) -> None:
    form = {"name": "Massa", "unit": "m²", "unit_price": "20"}

    assert office.browser.post("/servicos/novo", data=form, headers=headers).status_code == 303


def test_the_log_does_not_have_the_code_of_the_link(
    office: Office, visitor: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    _, code = office.sent()

    with caplog.at_level(logging.INFO, "buddi.access"):
        visitor.get(f"/o/{code}")

    assert "GET /o/{code} 200" in caplog.text
    assert code not in "".join(
        record.getMessage() for record in caplog.records if record.name == "buddi.access"
    )


def test_pages_do_not_load_anything_from_outside(office: Office) -> None:
    response = office.browser.get("/orcamentos")

    assert "default-src 'none'" in response.headers["content-security-policy"]
    assert response.headers["referrer-policy"] == "same-origin"
    assert response.headers["cache-control"] == "no-store"
    assert "http" not in re.sub(r"https://wa\.me", "", response.text)


def test_an_expired_session_asks_for_login(app: FastAPI, office: Office) -> None:
    app.dependency_overrides[clock] = lambda: NOW + SESSION_LENGTH - timedelta(seconds=1)
    assert office.browser.get("/orcamentos").status_code == 200

    app.dependency_overrides[clock] = lambda: NOW + SESSION_LENGTH
    assert office.browser.get("/orcamentos").status_code == 303


def test_a_failed_save_never_looks_like_a_success(
    app: FastAPI, office: Office, sessions: sessionmaker[Session]
) -> None:
    @contextmanager
    def begin() -> Iterator[Session]:
        with sessions.begin() as db:
            yield db
            raise RuntimeError("the connection dropped while saving")

    app.state.sessions = SimpleNamespace(begin=begin)
    browser = TestClient(app, cookies=office.browser.cookies, raise_server_exceptions=False)

    response = browser.post("/clientes/novo", data={"name": "Bia"}, follow_redirects=False)

    assert response.status_code == 500
    assert "nada foi salvo" in response.text
    assert "default-src" in response.headers["content-security-policy"]


def test_unknown_addresses_have_a_page(visitor: TestClient) -> None:
    response = visitor.get("/nada")

    assert (response.status_code, "Página não encontrada" in response.text) == (404, True)


def test_refuses_a_body_that_is_too_large(visitor: TestClient) -> None:
    assert visitor.post("/entrar", data={"email": "a" * BODY_LIMIT}).status_code == 413
