from collections.abc import Callable

import pytest

from tests.web.conftest import Office

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


def test_a_service_is_created_changed_and_removed(office: Office) -> None:
    form = {"name": "Massa corrida", "unit": "m²", "unit_price": "1.234,50"}
    assert office.browser.post("/servicos/novo", data=form).headers["location"] == "/servicos?aviso=salvo"
    assert "R$\u00a01.234,50" in office.browser.get("/servicos").text

    url = f"/servicos/{office.service}"
    office.browser.post(url, data=form | {"name": "Textura"})
    assert 'value="Textura"' in office.browser.get(url).text

    office.browser.post(f"{url}/apagar")
    assert office.browser.get(url).status_code == 404


def test_a_wrong_price_comes_back_as_typed(office: Office) -> None:
    response = office.browser.post(
        "/servicos/novo", data={"name": "Massa", "unit": "m²", "unit_price": "vinte"}
    )

    assert response.status_code == 422
    assert "Escreva um número, como 12,50." in response.text
    assert 'value="vinte"' in response.text
    assert 'value="Massa"' in response.text


def test_what_people_type_is_not_code(office: Office) -> None:
    name = "<script>alert(1)</script>"
    office.browser.post("/clientes/novo", data={"name": name})

    page = office.browser.get("/clientes").text
    assert name not in page
    assert "&lt;script&gt;" in page


def test_a_customer_with_quotes_is_not_removed(office: Office) -> None:
    office.draft()

    response = office.browser.post(f"/clientes/{office.customer}/apagar")

    assert response.status_code == 409
    assert "tem orçamentos e por isso não pode ser apagado" in response.text


def test_the_business_changes_its_logo(office: Office) -> None:
    assert office.browser.get("/negocio/logo").status_code == 404
    office.browser.post("/negocio/logo", files={"logo": ("logo.png", PNG)})

    logo = office.browser.get("/negocio/logo")
    assert (logo.content, logo.headers["content-type"]) == (PNG, "image/png")

    refused = office.browser.post("/negocio/logo", files={"logo": ("logo.png", b"<svg/>", "image/png")})
    assert refused.status_code == 422
    assert "Escolha uma imagem PNG, JPEG ou WebP" in refused.text
    assert office.browser.get("/negocio/logo").content == PNG


@pytest.mark.parametrize("path", ["/servicos/{service}", "/clientes/{customer}"])
def test_what_belongs_to_another_account_is_not_found(
    office: Office, new_office: Callable[[], Office], path: str
) -> None:
    other = new_office()
    url = path.format(service=other.service, customer=other.customer)

    assert other.browser.get(url).status_code == 200
    assert office.browser.get(url).status_code == 404
    assert office.browser.post(f"{url}/apagar").status_code == 404
    assert other.browser.get(url).status_code == 200
